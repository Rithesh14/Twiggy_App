"""A bounded, deterministic dispatcher. No model call has write authority."""

import base64
import hmac
import re
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field

from ..availability import clock_info, minute_of_day, schedule, serves_lunch
from .client import Data, Tools
from .conversation import hearty
from .delivery import Question, explain, question, tracking
from .language import Google, Intent, budget_answer, interpret, refine


class Turn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    turn_id: UUID
    revision: int = Field(strict=True, ge=0, le=2147483647)
    cart_version: int = Field(strict=True, ge=0)
    text: str = Field(strict=True, min_length=1, max_length=500)
    card_id: UUID | None = None


LIMIT_KEYS = frozenset(
    {
        "exclude_allergens",
        "max_total",
        "strict_under",
        "max_eta_minutes",
        "min_spice_level",
        "max_spice_level",
        "diet",
    }
)


def restrictions(filters: Data) -> Data:
    return {key: value for key, value in filters.items() if key in LIMIT_KEYS}


def describe_limits(filters: Data) -> str:
    parts: list[str] = []
    if diet := filters.get("diet"):
        parts.append(str(diet))
    for tag in filters.get("exclude_allergens") or ():
        parts.append("no " + str(tag).replace("_", " "))
    if (cap := filters.get("max_total")) is not None:
        amount = f"{Decimal(str(cap)).normalize():f}"
        parts.append(f"{'under' if filters.get('strict_under') else 'up to'} ₹{amount}")
    if (eta := filters.get("max_eta_minutes")) is not None:
        parts.append(f"within {eta} min")
    if (min_spice := filters.get("min_spice_level")) is not None:
        parts.append(f"spice {min_spice}+/5")
    if (max_spice := filters.get("max_spice_level")) is not None:
        parts.append(f"spice {max_spice} or less/5")
    if (qty := filters.get("quantity", 1)) > 1:
        parts.append(f"{qty} portions")
    return ", ".join(parts)


PUBLIC = (
    "revision",
    "reply",
    "reply_source",
    "fallback_reason",
    "options",
    "card",
    "order",
    "history",
    "activity",
    "search_guards",
    "question",
    "suggestions",
    "has_more",
    "orders",
    "recent",
)


MENU_FORMAT = 3


def stale_menu(data: Data) -> bool:
    return bool(data.get("options") or data.get("pool")) and data.get("menu_format") != MENU_FORMAT


def closed_menu(data: Data, minute: int) -> bool:
    # Invalidate the page as a unit so "the second one" never changes meaning.
    offers: list[Data] = data.get("pool") or data.get("options") or []
    for option in offers:
        if hours := option.get("open_hours"):
            window = schedule(hours)
            if window is None or not window.contains(minute):
                return True
    return False


def present(data: Data, cart: Data, fixed: str | None = None) -> Data:
    clock = clock_info(fixed)
    minute = minute_of_day(clock["time"])
    visible = {k: data[k] for k in PUBLIC if k in data}
    if card := visible.get("card"):
        if (
            not cart.get("can_preview")
            or card["version"] != cart["version"]
            or datetime.fromisoformat(card["expires_at"]) <= datetime.now(UTC)
        ):
            visible["card"] = None
    if data.get("version") != cart["version"] or stale_menu(data) or closed_menu(data, minute):
        visible.update(options=[], has_more=False)
        if data.get("options"):
            visible.update(
                reply="That menu is out of date. What should I look for now?", suggestions=True
            )
    elif visible.get("options"):
        options: list[Data] = []
        delivery: Data = cart.get("delivery") or {}
        for offer in visible["options"]:
            item = dict(offer)
            if (hours := item.pop("open_hours", None)) and (window := schedule(hours)):
                item["availability"] = window.status(minute)
            # Use verified minutes only. Rounded kilometres cannot reconstruct travel.
            if (prep := item.get("prep_minutes")) is not None:
                if cart.get("items") == [] and item["eta_minutes"] >= prep:
                    item["travel_minutes"] = item["eta_minutes"] - prep
                elif (
                    item.get("restaurant_id") == cart.get("restaurant_id")
                    and (travel := delivery.get("travel_minutes")) is not None
                    and item["eta_minutes"] >= prep + travel
                ):
                    item["travel_minutes"] = travel
                    item["basket_prep_minutes"] = item["eta_minutes"] - travel
            options.append(item)
        visible["options"] = options
    # Presentation data is never part of the cart frozen by preview_order.
    public_cart = cart.copy()
    if detail := public_cart.pop("delivery", None):
        visible["delivery"] = detail
    return {**visible, "cart": public_cart, "clock": clock}


def handle(session: str, card: str) -> str:
    # The DB stores only the public card ID and the commerce digest. Rotation
    # of the session also makes a prior delegated approval unusable.
    raw = hmac.digest(session.encode(), ("genie-review/" + card).encode(), "sha256")
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


class Reply(Exception):
    pass


def require(result: Data) -> Data:
    if not result["ok"]:
        raise Reply(result["message"])
    return result


class Controller:
    def __init__(
        self,
        tools: Tools,
        state: Data,
        turn: Turn,
        save: Callable[[], Awaitable[None]],
        google: Google | None,
        order_statuses: dict[str, str] | None = None,
    ):
        self.tools = tools
        self.s = state
        self.turn = turn
        self.save = save
        self.google = google
        self.order_statuses = order_statuses
        self.cart: Data = {}
        self.old = state.pop("card", None)
        self.key = "genie-" + str(turn.turn_id)
        self.s["question"] = None
        self.s["suggestions"] = False

    def order_history_flags(self) -> tuple[bool, bool]:
        if self.order_statuses is not None:
            statuses = list(self.order_statuses.values())
        else:
            orders: dict[str, Data] = self.s.get("orders") or {}
            statuses = [str(o.get("status", "")) for o in orders.values()]
        has_delivered = "DELIVERED" in statuses
        has_active = any(
            st in {"PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY"} for st in statuses
        )
        return has_delivered, has_active

    async def run(self) -> str:
        if not self.cart:
            self.cart = require(await self.tools.call("view_cart", {}))["cart"]
        if self.s.get("version") != self.cart["version"] or stale_menu(self.s):
            self.clear()
            self.s.pop("focus", None)
            self.old = None
        if not self.cart.get("can_preview"):
            self.old = None
        self.s["menu_format"] = MENU_FORMAT
        if self.s.get("uncertain"):
            return await self.recover()
        if self.turn.cart_version != self.cart["version"]:
            return "Your cart changed. Review the latest items before trying again."
        text = self.turn.text.strip()
        if inquiry := self.delivery_question():
            return await self.delivery(inquiry)
        waiting = self.s.pop("await_budget", False)
        if waiting:
            text = budget_answer(text)
        i = await interpret(text, self.google)
        if (
            waiting
            and i.action == "search"
            and "max_total" in i.filters
            and set(i.filters) <= {"max_total", "strict_under"}
        ):
            i.target = "budget_correction"
        if i.action == "reset":
            self.clear()
            self.s.pop("search_guards", None)
            return "Search filters cleared. Your profile and basket limits still apply. What sounds good?"
        if i.action == "clarify" and i.target == "deadline":
            return "What is the maximum delivery time in whole minutes? Try “show dosa within 25 minutes”."
        if i.action == "clarify":
            guards = restrictions(self.s.get("filters", {}))
            self.clear()
            self.s["filters"] = guards
            if i.target == "range":
                return "Which price range should I use? Try ₹400–₹700, lower price first."
            if i.target in {"budget", "diet_budget"}:
                if i.target == "diet_budget":
                    remembered = self.s.get("search_guards", {})
                    self.s["search_guards"] = refine(remembered, i.filters) or remembered
                self.s["await_budget"] = True
                self.s["filters"] = refine(i.filters, guards) or guards
                return "What is your maximum total budget in rupees?"
            if i.target == "selection":
                return "Which single dish would you like? I haven't changed your basket."
            if i.target == "party":
                return "How many portions, dietary restrictions and total budget should I use?"
            if i.target == "usual":
                return "Open My usual for recent deliveries. Which food preference should I apply?"
        if i.action == "search" and i.target == "budget_correction":
            # Keep the dish, dietary restrictions and tighter caps even after zero matches.
            previous = self.s.get("filters", {})
            updated = refine(previous, i.filters)
            if updated is None or self.s.get("replacement"):
                self.clear()
                self.s["filters"] = restrictions(updated or previous)
                return "Which dish should I search for with that budget?"
            reply = await self.search(
                Intent(
                    "search",
                    target=self.s.get("preference", ""),
                    filters=updated,
                    meal=self.s.get("meal", ""),
                    minimum_paise=i.minimum_paise,
                )
            )
            if updated.get("strict_under") and (
                not i.filters.get("strict_under") or updated["max_total"] < i.filters["max_total"]
            ):
                return f"I kept your earlier limit of under ₹{updated['max_total']:g}. " + reply
            if updated.get("max_total", 0) < i.filters.get("max_total", 0):
                return f"I kept your earlier ₹{updated['max_total']:g} limit. " + reply
            return reply
        if i.action == "refine" or (
            i.action == "search"
            and not i.target
            and not i.meal
            and not text.lower().startswith(
                (
                    "what ",
                    "what's ",
                    "bina ",
                    "kuch ",
                    "mujhe ",
                    "show ",
                    "find ",
                    "browse ",
                    "recommend ",
                    "suggest ",
                    "get me ",
                    "i want ",
                    "i would like ",
                    "i'd like ",
                )
            )
            and (self.s.get("options") or self.s.get("filters"))
            and i.filters
            and set(i.filters) <= LIMIT_KEYS
        ):
            updated = refine(self.s.get("filters", {}), i.filters)
            if updated is None:
                return self.conflict(i)
            if not (self.s.get("options") or self.s.get("filters")) or self.s.get("replacement"):
                self.clear()
                self.s["filters"] = restrictions(updated)
                return "Which dish should I search for with those limits?"
            i = Intent(
                "search",
                target=self.s.get("preference", ""),
                filters=updated,
                meal=self.s.get("meal", ""),
                minimum_paise=i.minimum_paise
                if i.minimum_paise is not None
                else self.s.get("minimum_paise"),
            )
        if i.action in {"named", "pick", "unavailable"} or i.target == "switch":
            previous = self.s.get("filters", {})
            # Preserve active guards even when a typed dish was outside the displayed page.
            guards = restrictions(previous)
            if i.target == "switch":
                guards.pop("max_eta_minutes", None)
            if (
                i.action in {"named", "pick"}
                and not self.s.get("options")
                and "max_eta_minutes" in i.filters
            ):
                # A new request can set its own delivery window after no matches.
                # The commerce service still enforces the basket's saved limits.
                guards.pop("max_eta_minutes", None)
            protected = refine(i.filters, guards)
            if protected is None:
                return self.conflict(i)
            if self.s.get("await_spice") and i.action in {"named", "pick"}:
                i.action = "search"
            if i.action == "named" and not self.s.get("replacement"):
                query = i.filters.get("query", "")
                if any(d["name"].casefold() == query for d in self.s.get("options", [])):
                    protected = {**previous, **protected}
                    i.meal = self.s.get("meal", "")
            i.filters = protected
            if i.minimum_paise is None and i.target != "switch":
                i.minimum_paise = self.s.get("minimum_paise")
        if i.action == "sort":
            if not self.s.get("filters") and not self.s.get("options"):
                if i.target == "fastest" and "delivery" in text.lower():
                    return await self.search(Intent("search", "fastest"))
                return "Which dishes should I compare?"
            if self.s.get("replacement"):
                return "Which replacement should I use?"
            return await self.search(
                Intent(
                    "search",
                    target=i.target,
                    filters=self.s["filters"],
                    meal=self.s.get("meal", ""),
                    minimum_paise=self.s.get("minimum_paise"),
                )
            )
        if i.action == "approve":
            return await self.approve()
        if i.action == "decline":
            return "Review closed. Nothing was ordered. Your basket is unchanged."
        if i.action == "preview":
            return await self.review()
        if i.action == "cart":
            if not self.cart["items"]:
                return "Your basket is empty. What would you like to eat?"
            if "CITY_CONFLICT" in self.cart["blockers"]:
                return await self.delivery(Question("eta", basket=True))
            if "RESTAURANT_CLOSED" in self.cart["blockers"]:
                return explain(
                    Question("hours"), self.cart.get("delivery") or {"is_open": False}, None
                )
            n = sum(d["quantity"] for d in self.cart["items"])
            return f"Your basket has {n} {'item' if n == 1 else 'items'} for ₹{self.cart['total']}. Estimated delivery is {self.cart['eta_minutes']} minutes."
        if i.action == "social":
            if i.target == "thanks":
                return "You’re welcome! Let me know if you’d like anything else."
            if i.target == "about":
                return (
                    "I’m Twiggy Genie, your food-ordering assistant. I can search open menus, "
                    "enforce your diet, allergen, and budget rules, update your basket, and "
                    "prepare orders for your confirmation."
                )
            return "I’m ready to help with food. How’s your day going?"
        if i.action == "unavailable":
            i.action = "search"
            reply = await self.search(i)
            return "I searched the local menu instead. Your basket is unchanged. " + reply
        if i.action in {"search", "pick", "named", "more"}:
            return await self.search(i)
        if i.action == "choose":
            return await self.choose(i.target)
        if i.action in {"milder", "cheaper", "set", "remove"}:
            return await self.line(i)
        if i.action in {"track", "cancel"}:
            return await self.order(i)
        if i.action == "clarify" and i.target == "drink":
            return "Review closed. Which drink would you like to add?"
        if i.action == "clarify" and i.target == "preference":
            return "Which dish or cuisine would you like?"
        self.s["suggestions"] = True
        if i.action == "help" and i.target:
            self.s["suggestions"] = not bool(self.s.get("options"))
            hello = i.target.capitalize() + "!"
            if self.cart["items"]:
                return f"{hello} Your basket comes to ₹{self.cart['total']}. Would you like to change it or review it?"
            if self.s.get("options"):
                return f"{hello} Would you like to choose from these dishes or find something else?"
            return (
                f"{hello} What are you craving today?"
                if i.target != "hello"
                else "Hello! Looking for a full meal or just a snack?"
            )
        if i.action == "help":
            return "I can find food, edit your basket or review an order. Try “show dosa” or choose a search below."
        return "Which dish should I look for? Try “show dosa under ₹300”. Your basket is unchanged."

    def conflict(self, i: Intent) -> str:
        """Discard stale choices while preserving independent constraints."""
        previous = self.s.get("filters", {})
        extra = restrictions(i.filters)
        spice = {"min_spice_level", "max_spice_level"}
        if any(key in extra for key in spice) and any(key in previous for key in spice):
            for key in spice:
                extra.pop(key, None)
                previous.pop(key, None)
            self.clear()
            self.s["filters"] = refine(previous, extra) or previous
            self.s["await_spice"] = True
            return "Those spice preferences conflict. Would you prefer mild or spicy?"
        self.clear()
        self.s["filters"] = refine(restrictions(previous), extra) or restrictions(previous)
        return "Which dish should I search for with those limits?"

    def clear(self) -> None:
        self.s.pop("delivery_question", None)
        self.s.pop("delivery_dish", None)
        self.s.pop("await_spice", None)
        self.s.pop("await_budget", None)
        self.s.pop("meal", None)
        self.s.pop("minimum_paise", None)
        self.s.pop("preference", None)
        self.s.update(pool=[], options=[], filters={}, has_more=False, replacement=None)

    async def search(self, i: Intent) -> str:
        if i.action == "more":
            if not self.s.get("has_more"):
                return "Which dish would you like to search for?"
            return self.list_options(self.s["offset"] + 4)
        # Persist explicit food exclusions and self-declared diets across
        # searches. One-off cuisine preferences are scoped to the search.
        remembered = self.s.get("search_guards", {})
        stated = {
            k: v
            for k, v in i.filters.items()
            if k == "exclude_allergens" or (k == "diet" and i.target == "diet_statement")
        }
        remembered = refine(remembered, stated) or remembered
        if remembered:
            self.s["search_guards"] = remembered
            i.filters = refine(i.filters, remembered) or i.filters
        self.clear()
        self.s["filters"] = i.filters
        self.s["meal"] = i.meal
        sorting = {
            "cheapest": "price",
            "lowest price": "price",
            "fastest": "eta_minutes",
            "highest rated": "rating",
        }
        self.s["preference"] = i.target if i.target == "hearty" or i.target in sorting else ""
        self.s["minimum_paise"] = i.minimum_paise
        result = await self.tools.call("search_restaurants", {**i.filters, "limit": 20})
        if result.get("code") == "FEATURE_UNAVAILABLE" and i.filters.get("prefer_usual"):
            return "Suggestions are off. Open My usual to enable them."
        if result.get("code") == "RESTAURANT_CLOSED":
            return str(result["message"])
        vendors = list(require(result)["restaurants"])
        # One cart read, plus room for a possible update and preview, within six calls.
        page_limit = 3 if i.action in {"named", "pick"} else 5
        cursors: set[str] = set()
        while cursor := result.get("next_cursor"):
            if cursor in cursors or len(cursors) >= page_limit - 1:
                return "There are too many kitchens to compare in one search. Which dish or cuisine should I narrow it to?"
            cursors.add(cursor)
            result = require(
                await self.tools.call(
                    "search_restaurants", {**i.filters, "limit": 20, "cursor": cursor}
                )
            )
            vendors.extend(result["restaurants"])
        offers: list[Data] = []
        seen: dict[str, tuple[str, Data]] = {}
        for vendor in vendors:
            if i.meal == "dinner" and vendor["cuisine"] == "Desserts":
                continue
            if i.meal == "lunch" and not serves_lunch(vendor.get("open_hours", "")):
                continue
            for dish in vendor["matches"]:
                key_id = dish["dish_id"]
                record = (vendor["restaurant_id"], dish)
                if key_id in seen:
                    if seen[key_id] != record:
                        return (
                            "The menu changed during this search. Would you like to search again?"
                        )
                    continue
                seen[key_id] = record
                # MCP enforces the upper cap and eligibility. Filter the lower bound
                # on the prospective basket total before pagination or selection.
                if i.minimum_paise is not None:
                    total = Decimal(str(self.cart["total"])) + Decimal(
                        str(dish["price"])
                    ) * i.filters.get("quantity", 1)
                    if total * 100 < i.minimum_paise:
                        continue
                offers.append(
                    {
                        **dish,
                        "restaurant": vendor["name"],
                        "restaurant_id": vendor["restaurant_id"],
                        "open_hours": vendor.get("open_hours"),
                        "distance_km": vendor.get("distance_km"),
                        "quantity": i.filters.get("quantity", 1),
                    }
                )
        if i.minimum_paise is not None:
            lower = Decimal(i.minimum_paise) / 100
            upper = Decimal(str(i.filters["max_total"])) - (
                Decimal("0.01") if i.filters.get("strict_under") else 0
            )
            eff: Data = self.cart.get("effective_constraints") or {}
            raw_cap = eff.get("max_total")
            cap = Decimal(str(raw_cap)) if raw_cap is not None else None
            if cap is not None and lower > cap:
                return f"Your basket limit is ₹{cap}. Would you like options within that limit?"
            if lower > upper:
                return "Those prices conflict with the previous search. What range should I search for?"
            top = min(upper, cap) if cap is not None else upper
            band = f"₹{lower}–₹{top.normalize():f}"
        else:
            band = ""
        if not offers:
            effective = {
                k: v
                for k, v in restrictions(self.cart.get("effective_constraints") or {}).items()
                if v is not None and v != []
            }
            active = refine(effective, restrictions(i.filters)) or restrictions(i.filters)
            if (qty := i.filters.get("quantity", 1)) > 1:
                active = {**active, "quantity": qty}
            note = describe_limits(active)
            within = f" ({note})" if note else ""
            guards = self.s.get("search_guards")
            guards_note = (
                f' Active chat limits: {describe_limits(guards)}. Say "reset search" to clear them.'
                if guards
                else ""
            )
            if band:
                return f"No eligible basket total in {band}.{guards_note} Would you like to try another budget?"
            if i.filters.get("prefer_usual"):
                has_delivered, has_active = self.order_history_flags()
                if not has_delivered and has_active:
                    return (
                        "Your recent orders are still being delivered. My usual only includes "
                        "delivered orders — try again once one is delivered, or browse the menu now."
                    )
                if not has_delivered:
                    return (
                        "You don't have any delivered orders yet. My usual builds suggestions "
                        "from delivered orders. What dish would you like to browse?"
                    )
                return f"No recent delivered dish is eligible right now.{guards_note} What else would you like?"
            if "restaurant_name" in i.filters:
                return f"I couldn't match an open kitchen with that exact name{within}.{guards_note} Which kitchen or dish should I try?"
            if "max_eta_minutes" in i.filters:
                return f"I found no matching dish within {i.filters['max_eta_minutes']} minutes{within}.{guards_note} Would you like to try another dish?"
            if i.filters.get("cuisine") == "Desserts":
                return f"I couldn't find an available dessert that fits your preferences{within}.{guards_note} Would you like a snack instead?"
            if self.cart.get("items"):
                blockers = [
                    str(b).replace("_", " ").lower() for b in self.cart.get("blockers") or ()
                ]
                if blockers:
                    reason = ", ".join(blockers)
                    return (
                        f"Your basket has an item that conflicts with your current profile ({reason}). "
                        f"Remove it from Your basket to search all open kitchens in your city."
                        f"{guards_note} Would you like to remove it or browse other dishes from that kitchen?"
                    )
                return f"I couldn't add a match from your basket’s kitchen within your limits{within}.{guards_note} Would you like to see other dishes from that kitchen?"
            if "max_total" in i.filters:
                return f"I couldn't find a match with that ₹{i.filters['max_total']:g} limit{within}.{guards_note} Would you like to try another dish?"
            if "query" in i.filters:
                return f"I couldn't find that dish on the available menus within your preferences{within}.{guards_note} What else sounds good?"
            return f"I couldn't find a dish that fits those preferences{within}.{guards_note} Which cuisine should I check?"
        # Preserve the server's ordering and bound persisted search results.
        if i.target == "hearty":
            offers.sort(key=lambda d: not hearty(d["name"]))
        if key := sorting.get(i.target):
            offers.sort(key=lambda dish: dish[key], reverse=key == "rating")
        self.s["pool"] = offers[:40]
        self.list_options(0)
        if i.target == "fastest":
            return f"Shortest delivery time first. The quickest estimate is {offers[0]['eta_minutes']} minutes. Which one would you like?"
        if i.target in sorting:
            label = {
                "price": "Lowest price",
                "eta_minutes": "Shortest delivery time",
                "rating": "Highest dish rating",
            }
            return f"{label[sorting[i.target]]} first. Which one would you like?"
        if band and i.action != "named":
            if not self.cart.get("items") and i.filters.get("quantity", 1) == 1:
                return f"These portions cost {band} each. Which would you like?"
            return f"These choices bring your basket to {band}. Prices are per portion. Which should I add?"
        if i.filters.get("prefer_usual"):
            return "These are eligible dishes from your recent deliveries at today’s prices. Which should I add?"
        if i.action == "pick":
            summary = await self.choose("first")
            first = offers[0]
            return (
                f"I chose the top match for your limits (spice {first['spice_level']}/5, "
                f"{self.cart['eta_minutes']} min). {summary}"
            )
        if i.action == "named":
            if (
                len(offers) == 1
                and offers[0]["name"].casefold() == i.filters.get("query", "").casefold()
            ):
                return await self.choose("first")
            if len(offers) > 1 and all(
                d["name"].casefold() == i.filters.get("query", "").casefold() for d in offers
            ):
                return "Several kitchens offer that dish. Which kitchen should I add it from?"
            return "Which of these dishes should I add?"
        if i.target == "hearty":
            if hearty(offers[0]["name"]):
                return "I’ve put meal options first. The menus don’t list portion sizes. Which would you like?"
            return "These fit your budget, but the menus don’t list portion sizes. Which would you like?"
        if i.filters.get("quantity", 1) > 1:
            return f"Here are matching dishes for {i.filters['quantity']} portions of the same dish. Prices are per portion. Which should I add?"
        if "max_eta_minutes" in i.filters:
            best = min(d["eta_minutes"] for d in self.s["options"])
            return f"These estimates are within {i.filters['max_eta_minutes']} minutes. The quickest on this page is {best} min. Which one would you like?"
        if i.filters.get("cuisine") == "Desserts":
            return "Here are some sweet options for after your meal. Which one looks good?"
        if i.filters.get("max_spice_level") == 2:
            return (
                "These are mild, with a spice rating of 2 or less out of 5. Which one looks good?"
            )
        if "max_total" in i.filters:
            relation = "under" if i.filters.get("strict_under") else "at or below"
            return f"These keep your total {relation} ₹{i.filters['max_total']:g}. Which one would you like?"
        if len(offers) == 1:
            return "I found one match. Would you like to add it?"
        return "Here are a few options from open kitchens. Which one sounds good?"

    def list_options(self, offset: int) -> str:
        pool = self.s["pool"]
        self.s.update(
            offset=offset, options=pool[offset : offset + 4], has_more=len(pool) > offset + 4
        )
        return "Here are more matching dishes."

    async def choose(self, target: str) -> str:
        options: list[Data] = self.s.get("options", [])
        index = {"first": 0, "second": 1, "third": 2, "fourth": 3}.get(target)
        if target.isdigit():
            index = int(target) - 1
        if target in {"that", "it"} and len(options) == 1:
            index = 0
        if index is not None and 0 <= index < len(options):
            target = options[index]["dish_id"]
        choice = next((d for d in options if d["dish_id"] == target.upper()), None)
        if not choice:
            if not options:
                return "There’s no dish to select yet. What would you like me to find?"
            return f"Please pick an option from 1 to {len(options)}. Which one should I add?"
        if replacement := self.s.get("replacement"):
            return await self.swap(choice, replacement[0], replacement[1])
        filters = self.s["filters"]
        if choice.get("restaurant"):
            self.s["kitchen"] = {"id": choice["restaurant_id"], "name": choice["restaurant"]}
        rules = restrictions(filters)
        return await self.edit(
            {
                "dish_id": choice["dish_id"],
                "restaurant_id": choice["restaurant_id"],
                "quantity": filters.get("quantity", 1),
                "constraints": rules,
            }
        )

    async def line(self, i: Intent) -> str:
        lines: list[Data] = self.cart["items"]
        if (
            i.action == "cheaper"
            and i.target == "it"
            and self.s.get("options")
            and not self.s.get("replacement")
        ):
            # Compare with the first displayed price. No automatic replacement.
            price = self.s["options"][0]["price"]
            less = [d for d in self.s["pool"] if d["price"] < price]
            if not less:
                return f"I couldn't find a cheaper match than ₹{price} per portion in these results. Would you like another dish?"
            self.s["pool"] = sorted(less, key=lambda d: d["price"])
            self.list_options(0)
            return f"These cost less than ₹{price} per portion. Which one would you like?"
        if not lines:
            return "Your basket is empty. Which dish would you like to add?"
        target = i.target
        if target in {"it", "that", "this", "last", "last item", "last one", "one"}:
            if len(lines) == 1:
                target = lines[0]["dish_id"]
            else:
                target = self.s.get("focus") or ""
        for n, word in enumerate(("first", "second", "third", "fourth")):
            if target in {word, f"{word} one", f"{word} item", f"item {n + 1}"}:
                target = lines[n]["dish_id"] if n < len(lines) else ""
                break
        found = [
            row
            for row in lines
            if row["dish_id"] == target.upper() or row["name"].lower() == target
        ]
        if not found and len(target) >= 3 and re.fullmatch(r"[\w -]+", target):
            # Only complete words and exactly one match. Do not guess among sizes.
            found = [
                row
                for row in lines
                if re.search(r"\b" + re.escape(target) + r"\b", row["name"].casefold())
            ]
        if len(found) != 1:
            return "Which basket item do you mean? Use the item number or dish ID in your basket."
        line = found[0]
        dish = line["dish_id"]
        if i.action == "set":
            if line["quantity"] == i.quantity:
                return f"That line is already at {i.quantity}. No change made."
            return await self.edit({"dish_id": dish, "operation": "set", "quantity": i.quantity})
        if i.action == "remove":
            return await self.edit({"dish_id": dish, "operation": "remove"})
        result = require(
            await self.tools.call(
                "get_menu",
                {
                    "restaurant_id": self.cart["restaurant_id"],
                    "limit": 50,
                    **self.s.get("search_guards", {}),
                },
                replacement=(dish, i.action),
            )
        )
        self.clear()
        if not result["dishes"]:
            return "No eligible replacement fits. Your basket is unchanged."
        if i.action == "milder":
            return await self.swap(result["dishes"][0], dish, "milder")
        kitchen = self.s.get("kitchen", {})
        label = (
            kitchen["name"]
            if kitchen.get("id") == self.cart["restaurant_id"]
            else f"Kitchen {self.cart['restaurant_id']}"
        )
        self.s.update(
            options=[
                {
                    **d,
                    "quantity": line["quantity"],
                    "restaurant": label,
                    "restaurant_id": self.cart["restaurant_id"],
                }
                for d in sorted(result["dishes"], key=lambda d: d["price"])[:4]
            ],
            replacement=[dish, "cheaper"],
        )
        return "These alternatives cost less. Which should replace the selected item?"

    async def swap(self, choice: Data, old: str, mode: str) -> str:
        args: Data = {"dish_id": choice["dish_id"], "operation": "swap", "replace_dish_id": old}
        if mode == "milder":
            args["constraints"] = {"max_spice_level": choice["spice_level"]}
        return await self.edit(args, (old, mode))

    async def edit(self, args: Data, replacement: tuple[str, str] | None = None) -> str:
        if args.get("operation") != "remove" and self.s.get("search_guards"):
            guards = refine(args.get("constraints", {}), self.s["search_guards"])
            if guards is None:
                raise Reply("Which food restrictions should I use? Your basket is unchanged.")
            args["constraints"] = guards
        result = await self.tools.call(
            "add_to_cart",
            {**args, "expected_version": self.cart["version"], "request_id": self.key},
            replacement=replacement,
        )
        if not result["ok"] and result.get("code") == "BUDGET_EXCEEDED":
            eff: Data = self.cart.get("effective_constraints") or {}
            cap = eff.get("max_total")
            if cap is None:
                return "That would exceed the active budget limit. Your basket is unchanged. Would you like a cheaper option?"
            return f"That would exceed your ₹{cap} limit. Your basket is unchanged. Would you like a cheaper option?"
        require(result)
        self.cart = result["cart"]
        self.clear()
        if args.get("operation") != "remove":
            self.s["focus"] = args["dish_id"]
        elif self.s.get("focus") == args["dish_id"]:
            self.s.pop("focus", None)
        if self.cart["can_preview"]:
            preview = await self.review()
            if args.get("operation") == "remove":
                return "Removed that item. " + preview
            line = next((d for d in self.cart["items"] if d["dish_id"] == args["dish_id"]), None)
            if line:
                return (
                    f"Your basket now has {line['quantity']} of that dish. Total ₹{self.cart['total']}. "
                    + preview
                )
            return preview
        return (
            "Basket updated. Review any remaining restrictions."
            if self.cart["items"]
            else "Your basket is empty."
        )

    def card(self, result: Data, identifier: str, stage: int) -> str:
        self.cart = result["cart"]
        self.s["card"] = {
            "id": identifier,
            "expires_at": result["expires_at"],
            "version": self.cart["version"],
            "stage": stage,
            "high": stage == 2 or result["requires_second_confirmation"],
            "destination": "Saved address · " + result["delivery_label"].rsplit(" • ", 1)[-1],
        }
        return (
            "One more approval is required above ₹2,000. Review the total again."
            if stage == 2
            else "Please review the items, delivery and total before confirming."
        )

    async def review(self) -> str:
        identifier = str(uuid4())
        payload: Data = {"expected_version": self.cart["version"]}
        if self.s.get("search_guards"):
            payload["constraints"] = self.s["search_guards"]
        data = require(
            await self.tools.call(
                "preview_order",
                payload,
                challenge=handle(self.tools.session, identifier),
            )
        )
        return self.card(data, identifier, 1)

    async def approve(self) -> str:
        if "RESTAURANT_CLOSED" in self.cart.get("blockers", []):
            return "This kitchen is closed. No order was placed. Your basket is unchanged."
        if not self.old or str(self.turn.card_id) != self.old["id"]:
            return "No current review matches that approval. Would you like a new preview?"
        self.s["uncertain"] = self.key
        await self.save()
        next_id = str(uuid4())
        data = await self.tools.call(
            "place_order",
            {"confirmation_id": handle(self.tools.session, self.old["id"]), "request_id": self.key},
            challenge=handle(self.tools.session, next_id),
        )
        if data.get("code") == "RECONFIRM_REQUIRED":
            self.s.pop("uncertain")
            return self.card(data, next_id, 2)
        self.s.pop("uncertain")
        self.record(require(data)["order"])
        self.clear()
        self.cart = require(await self.tools.call("view_cart", {"cart_id": self.cart["cart_id"]}))[
            "cart"
        ]
        return "Order placed. You can follow delivery here."

    def record(self, order: Data) -> None:
        self.s["order"] = order
        orders = self.s.setdefault("orders", {})
        key = order["order_id"]
        orders[key] = order
        recent = [key, *(k for k in self.s.get("recent", []) if k != key)][:5]
        self.s["recent"] = recent
        self.s["orders"] = {k: orders[k] for k in recent}

    async def recover(self) -> str:
        result = await self.tools.call(
            "track_order", {"order_id": "request:" + self.s["uncertain"]}
        )
        if result["ok"]:
            self.s.pop("uncertain")
            self.record(result["order"])
            return "I found your order receipt. No repeat submission was made."
        if result.get("code") == "NOT_FOUND" and self.turn.text.lower().strip() == "review again":
            self.s.pop("uncertain")
            return await self.review()
        return "I couldn't verify the receipt. Check tracking again, or type “review again” to request a fresh preview."

    def delivery_question(self) -> Question | None:
        previous = self.s.pop("delivery_dish", None)
        q = question(self.turn.text, self.s.pop("delivery_question", None))
        if (
            previous
            and q
            and q.topic in {"eta", "distance", "hours"}
            and q.position is None
            and not q.basket
            and re.search(r"\b(it|this|that|its)\b", self.turn.text, re.I)
        ):
            for pos, offer in enumerate(self.s.get("options") or [], 1):
                if offer["dish_id"] == previous:
                    return replace(q, position=pos)
        return q

    async def delivery(self, q: Question) -> str:
        if q.topic == "formula":
            return explain(q, {}, None)
        options: list[Data] = self.s.get("options") or []
        has_basket = bool(self.cart["items"])
        active = [
            key
            for key, o in self.s.get("orders", {}).items()
            if o["status"] not in {"CANCELLED", "DELIVERED"}
        ]
        if q.topic == "order" or (
            q.topic == "eta"
            and not q.basket
            and q.position is None
            and active
            and not options
            and not has_basket
        ):
            key = active[0] if len(active) == 1 else ""
            return await self.order(Intent("track", key), hindi=q.hindi)
        if not q.position and not q.basket and q.topic == "eta" and active:
            return "Do you mean a placed order or the food you're choosing?"
        if q.position is None and (has_basket or q.basket):
            if not has_basket:
                return "Your basket is empty. Which dish should I check?"
            if "CITY_CONFLICT" in self.cart.get("blockers", []):
                return "That kitchen is in a different city. Which dish should I look for here?"
            return explain(
                q,
                self.cart.get("delivery") or {},
                self.cart.get("eta_minutes"),
                multiple=len(self.cart["items"]) > 1,
            )
        if not options:
            return "Which dish should I look up to check delivery?"
        if (
            q.position is None
            and len(options) > 1
            and (q.topic == "eta" or len({o["restaurant_id"] for o in options}) != 1)
        ):
            self.s["delivery_question"] = dict(
                topic=q.topic, deadline=q.deadline, strict=q.strict, hindi=q.hindi
            )
            return "Which option should I check? You can say “the first one”."
        if (pos := q.position or 1) > len(options):
            return "Which of the displayed options should I check?"
        target = options[pos - 1]
        if not target.get("restaurant_id"):
            self.clear()
            return "I need to refresh those options. Which dish would you like?"
        # Recheck rather than quoting a stored result after a closure or menu update.
        args = {
            "restaurant_id": target["restaurant_id"],
            "limit": 50,
            "quantity": target.get("quantity", 1),
        }
        result = require(
            await self.tools.call("get_menu", args, replacement=self.s.get("replacement"))
        )
        facts: Data = result.get("delivery") or {}
        if not result["is_open"]:
            self.clear()
            return explain(q, {**facts, "is_open": False}, None)
        if q.position:
            self.s["delivery_dish"] = target["dish_id"]
        if q.topic != "eta":
            return explain(q, facts, None)
        dish = next((d for d in result["dishes"] if d["dish_id"] == target["dish_id"]), None)
        if not dish or any(
            dish[k] != target.get(k) for k in ("eta_minutes", "price", "name", "prep_minutes")
        ):
            self.clear()
            return "That option changed. Shall I search again for a current estimate?"
        eta = dish["eta_minutes"]
        travel = facts.get("travel_minutes")
        if travel is not None and eta - travel >= dish["prep_minutes"]:
            facts = {**facts, "prep_minutes": eta - travel}
        return explain(
            q, facts, eta, multiple=bool(self.cart["items"]) and not self.s.get("replacement")
        )

    async def order(self, i: Intent, *, hindi: bool = False) -> str:
        orders: dict[str, Data] = self.s.get("orders", {})
        ids = [
            key
            for key, o in orders.items()
            if i.action == "track" or o["status"] not in {"CANCELLED", "DELIVERED"}
        ]
        if i.action == "track" and not ids and not i.target:
            return "You haven’t placed an order in this chat yet. What would you like to eat?"
        if not i.target and (len(ids) != 1 or (i.action == "cancel" and self.cart["items"])):
            return "Which order do you mean? Choose an order below or edit your basket."
        key = i.target or ids[0]
        if key not in orders:
            return "Which of your displayed orders should I check?"
        result = await self.tools.call(i.action + "_order", {"order_id": key})
        if i.action == "cancel" and result.get("code") == "TOO_LATE_TO_CANCEL":
            tracked = require(await self.tools.call("track_order", {"order_id": key}))
            self.record(tracked["order"])
        order = require(result)["order"]
        self.record(order)
        return tracking(order, hindi)
