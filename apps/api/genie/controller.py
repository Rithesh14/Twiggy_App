"""A bounded, deterministic dispatcher. No model call has write authority."""

import base64
import hmac
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field

from .client import Data, Tools
from .language import Google, Intent, interpret, refine


class Turn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    turn_id: UUID
    revision: int = Field(strict=True, ge=0, le=2147483647)
    cart_version: int = Field(strict=True, ge=0)
    text: str = Field(strict=True, min_length=1, max_length=500)
    card_id: UUID | None = None


PUBLIC = (
    "revision",
    "reply",
    "options",
    "card",
    "order",
    "history",
    "question",
    "has_more",
    "orders",
    "recent",
)


def present(data: Data, cart: Data) -> Data:
    visible = {k: data[k] for k in PUBLIC if k in data}
    if card := visible.get("card"):
        if card["version"] != cart["version"] or datetime.fromisoformat(
            card["expires_at"]
        ) <= datetime.now(UTC):
            visible["card"] = None
    if data.get("version") != cart["version"]:
        visible.update(options=[], has_more=False)
    return {**visible, "cart": cart}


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
    ):
        self.tools = tools
        self.s = state
        self.turn = turn
        self.save = save
        self.google = google
        self.cart: Data = {}
        self.old = state.pop("card", None)
        self.key = "genie-" + str(turn.turn_id)
        self.s["question"] = None

    async def run(self) -> str:
        self.cart = require(await self.tools.call("view_cart", {}))["cart"]
        if self.s.get("version") != self.cart["version"]:
            self.clear()
            self.old = None
        if self.s.get("uncertain"):
            return await self.recover()
        if self.turn.cart_version != self.cart["version"]:
            return "Your cart changed. Review the latest items before trying again."
        text = self.turn.text.strip()
        if (
            self.s.pop("await_budget", False)
            and text.isascii()
            and text.isdigit()
            and len(text) <= 8
        ):
            text = "up to " + text
        i = await interpret(text, self.google)
        if i.action == "clarify":
            self.clear()
            if i.target == "budget":
                self.s["await_budget"] = True
                return "What is your maximum total budget in rupees?"
            if i.target == "party":
                return "How many portions, dietary restrictions and total budget should I use?"
            if i.target == "usual":
                return "Open My usual for recent deliveries. Which food preference should I apply?"
        if i.action == "refine" or (
            i.action == "search"
            and not i.meal
            and not text.lower().startswith(
                (
                    "show ",
                    "find ",
                    "browse ",
                    "recommend ",
                    "suggest ",
                    "get me ",
                    "i want ",
                    "i'd like ",
                )
            )
            and self.s.get("options")
            and i.filters
            and set(i.filters)
            <= {
                "exclude_allergens",
                "max_total",
                "strict_under",
                "max_eta_minutes",
                "min_spice_level",
                "max_spice_level",
                "diet",
            }
        ):
            updated = refine(self.s.get("filters", {}), i.filters)
            if updated is None or not self.s.get("options") or self.s.get("replacement"):
                self.clear()
                return "Which dish should I search for with those limits?"
            i = Intent("search", filters=updated, meal=self.s.get("meal", ""))
        if i.action == "approve":
            return await self.approve()
        if i.action == "decline":
            return "Review closed. Nothing was ordered. Your basket is unchanged."
        if i.action == "preview":
            return await self.review()
        if i.action == "cart":
            return "Here is your current basket."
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
        if i.action == "unavailable":
            return "Language service unavailable. No changes made. You can still use the basket controls."
        return "What would you like to find or change? Please send one request at a time."

    def clear(self) -> None:
        self.s.pop("await_budget", None)
        self.s.pop("meal", None)
        self.s.update(pool=[], options=[], filters={}, has_more=False, focus=None, replacement=None)

    async def search(self, i: Intent) -> str:
        if i.action == "more":
            if not self.s.get("has_more"):
                return "Which dish would you like to search for?"
            return self.list_options(self.s["offset"] + 4)
        self.clear()
        self.s["filters"] = i.filters
        self.s["meal"] = i.meal
        result = await self.tools.call("search_restaurants", {**i.filters, "limit": 20})
        if result.get("code") == "FEATURE_UNAVAILABLE" and i.filters.get("prefer_usual"):
            return "Suggestions are off. Open My usual to enable them."
        if result.get("code") == "RESTAURANT_CLOSED":
            return "No kitchens are open in your city right now. Please try again later."
        require(result)
        offers: list[Data] = []
        for vendor in result["restaurants"]:
            if i.meal == "dinner" and vendor["cuisine"] == "Desserts":
                continue
            if i.meal == "lunch":
                start, end = vendor["open_hours"].split("-")
                if not (
                    start <= "12:30" < end if start < end else "12:30" >= start or "12:30" < end
                ):
                    continue
            for dish in vendor["matches"]:
                offers.append(
                    {**dish, "restaurant": vendor["name"], "restaurant_id": vendor["restaurant_id"]}
                )
        if not offers:
            if i.filters.get("prefer_usual"):
                return "No recent delivered dish is eligible right now. What else would you like?"
            if "restaurant_name" in i.filters:
                return "I couldn't match that exact restaurant with your limits. Which restaurant should I try?"
            return "No dish meets all of those limits. What else would you like to try?"
        # Preserve the server's ordering and bound persisted search results.
        self.s["pool"] = offers[:40]
        self.list_options(0)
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
            return "Which of these dishes should I add?"
        if i.filters.get("quantity", 1) > 1:
            return f"Here are matching dishes for {i.filters['quantity']} portions of the same dish. Prices are per portion. Which should I add?"
        return "Here are matching dishes, ranked by the kitchen search. Choose one to add it."

    def list_options(self, offset: int) -> str:
        pool = self.s["pool"]
        self.s.update(
            offset=offset, options=pool[offset : offset + 4], has_more=len(pool) > offset + 4
        )
        return "Here are more matching dishes."

    async def choose(self, target: str) -> str:
        options: list[Data] = self.s.get("options", [])
        index = {"first": 0, "second": 1, "third": 2}.get(target)
        if target.isdigit():
            index = int(target) - 1
        if target in {"that", "it"} and len(options) == 1:
            index = 0
        if index is not None and 0 <= index < len(options):
            target = options[index]["dish_id"]
        choice = next((d for d in options if d["dish_id"] == target.upper()), None)
        if not choice:
            return "Which displayed dish should I add?"
        if replacement := self.s.get("replacement"):
            return await self.swap(choice, replacement[0], replacement[1])
        filters = self.s["filters"]
        rules = {
            k: v
            for k, v in filters.items()
            if k not in {"query", "quantity", "restaurant_name", "cuisine", "prefer_usual"}
        }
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
        target = i.target
        if target in {"it", "that", "this", "last", "last item", "last one", "one"}:
            if len(lines) == 1:
                target = lines[0]["dish_id"]
            else:
                target = self.s.get("focus") or ""
        found = [
            row
            for row in lines
            if row["dish_id"] == target.upper() or row["name"].lower() == target
        ]
        if len(found) != 1:
            return "Which basket item do you mean? Use its dish ID."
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
                {"restaurant_id": self.cart["restaurant_id"], "limit": 50},
                replacement=(dish, i.action),
            )
        )
        self.clear()
        if not result["dishes"]:
            return "No eligible replacement fits. Your basket is unchanged."
        if i.action == "milder":
            return await self.swap(result["dishes"][0], dish, "milder")
        self.s.update(
            options=sorted(result["dishes"], key=lambda d: d["price"])[:4],
            replacement=[dish, "cheaper"],
        )
        return "These alternatives cost less. Which should replace the selected item?"

    async def swap(self, choice: Data, old: str, mode: str) -> str:
        args: Data = {"dish_id": choice["dish_id"], "operation": "swap", "replace_dish_id": old}
        if mode == "milder":
            args["constraints"] = {"max_spice_level": choice["spice_level"]}
        return await self.edit(args, (old, mode))

    async def edit(self, args: Data, replacement: tuple[str, str] | None = None) -> str:
        result = require(
            await self.tools.call(
                "add_to_cart",
                {**args, "expected_version": self.cart["version"], "request_id": self.key},
                replacement=replacement,
            )
        )
        self.cart = result["cart"]
        self.clear()
        if args.get("operation") != "remove":
            self.s["focus"] = args["dish_id"]
        if self.cart["can_preview"]:
            return await self.review()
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
        data = require(
            await self.tools.call(
                "preview_order",
                {"expected_version": self.cart["version"]},
                challenge=handle(self.tools.session, identifier),
            )
        )
        return self.card(data, identifier, 1)

    async def approve(self) -> str:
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

    async def order(self, i: Intent) -> str:
        orders: dict[str, Data] = self.s.get("orders", {})
        ids = [
            key
            for key, o in orders.items()
            if i.action == "track" or o["status"] not in {"CANCELLED", "DELIVERED"}
        ]
        if not i.target and (len(ids) != 1 or (i.action == "cancel" and self.cart["items"])):
            return "Which order do you mean? Choose an order below or edit your basket."
        key = i.target or ids[0]
        if key not in orders:
            return "Which of your displayed orders should I check?"
        result = require(await self.tools.call(i.action + "_order", {"order_id": key}))
        order = result["order"]
        self.record(order)
        return "Order " + order["status"].lower().replace("_", " ") + "."
