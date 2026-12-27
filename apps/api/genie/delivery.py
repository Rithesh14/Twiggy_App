"""Read-only delivery questions. Resolve references before making any factual claim."""

import re
from dataclasses import dataclass

from ..contracts import TRAVEL_KMH
from .client import Data
from .conversation import normalize_durations


@dataclass(frozen=True)
class Question:
    topic: str
    position: int | None = None
    basket: bool = False
    hindi: bool = False
    deadline: int | None = None
    strict: bool = False


_POSITIONS = {"first": 1, "second": 2, "third": 3, "fourth": 4}
_SLOT = re.compile(
    r"\b(?:the )?(?:(first|second|third|fourth)(?: one| option| dish| restaurant| kitchen)?|(?:option|dish) (?:number )?([1-9]\d?))\b"
)
_HINDI = {
    "kitna time lagega": "eta",
    "kitna samay lagega": "eta",
    "delivery mein kitna time lagega": "eta",
    "delivery kab hogi": "eta",
    "कितना समय लगेगा": "eta",
    "कितना टाइम लगेगा": "eta",
    "kitna door hai": "distance",
    "kitni door hai": "distance",
    "कितनी दूर है": "distance",
    "kab band hoga": "hours",
    "restaurant kab band hoga": "hours",
    "abhi khula hai kya": "hours",
    "mera order kab aayega": "order",
    "order kab aayega": "order",
    "मेरा ऑर्डर कब आएगा": "order",
}


def question(message: str, pending: Data | None = None) -> Question | None:
    value = " ".join(message.lower().replace("’", "'").split()).rstrip("?.!।")
    value = re.sub(r"^(?:please |(?:can|could) you tell me )", "", value)
    value = normalize_durations(value)
    if value in _HINDI:
        return Question(_HINDI[value], hindi=True)
    if re.fullmatch(
        r"how long (?:until my (?:food|order) (?:gets here|arrives)|will my order take)|"
        r"(?:when will i (?:get|receive) (?:my |the )?(?:order|food)|when (?:does|will|is) (?:my |the )?(?:order|food|delivery) (?:arrive|coming|due|get here|be delivered)|how (?:long|many minutes) (?:until|till|for) my order|how (?:long|many minutes) (?:left|remaining)(?: on my order)?|(?:what is |what's )?(?:my )?order eta)",
        value,
    ):
        return Question("order")
    if re.fullmatch(
        r"how (?:is (?:the )?(?:eta|delivery time) calculated|do you calculate (?:the )?(?:eta|delivery time))",
        value,
    ):
        return Question("formula")
    slot = _SLOT.search(value)
    pos = None
    if slot:
        pos = _POSITIONS[slot[1]] if slot[1] else int(slot[2])
        if pending and slot.span() == (0, len(value)):
            return Question(position=pos, **pending)
        value = value[: slot.start()] + "it" + value[slot.end() :]
    basket = bool(re.search(r"\b(?:cart|basket)\b", value))
    value = re.sub(r"\b(?:my |the |this )?(?:cart|basket)\b", "it", value)
    if match := re.fullmatch(
        r"(?:can i get (?:it|this|that)|(?:can|does|will) (?:it|this|that) (?:arrive|get here|be delivered)) (?:in )?(within|under|less than|in|at most) (\d{1,3})\s*min(?:ute)?s?",
        value,
    ):
        return Question(
            "eta", pos, basket, deadline=int(match[2]), strict=match[1] in {"under", "less than"}
        )
    if re.fullmatch(
        r"(?:(?:what is|what's|show|tell me|give me|check) )?(?:(?:my|the|its) )?(?:eta|estimated delivery time|delivery time|delivery estimate|prep time|preparation time|travel time|delivery details)(?: (?:for|of) (?:it|this|that))?"
        r"|how (?:long|much time|many minutes) (?:will|does|would) (?:it|this|that|delivery|my food|my order|the delivery) take(?: to (?:arrive|deliver|prepare|reach me))?"
        r"|how (?:long|many minutes) (?:for|until|to) (?:delivery|it)|how long|how soon can i get (?:this|it)"
        r"|why (?:does it take so long|is (?:the )?(?:eta|delivery time) so (?:high|long))|how fast can you deliver",
        value,
    ):
        return Question("eta", pos, basket)
    if re.fullmatch(
        r"how far (?:away )?is (?:it|this|that|(?:this|the) (?:restaurant|kitchen))(?: from (?:me|here))?|(?:what is |what's )?(?:the )?distance(?: (?:for|to) it)?",
        value,
    ):
        return Question("distance", pos, basket)
    if re.fullmatch(
        r"(?:when|what time) (?:does|will) (?:it|(?:the|this|that) (?:kitchen|restaurant)) (?:open|close|shut)|is (?:it|(?:the|this|that) (?:kitchen|restaurant)) (?:still )?(?:open|closed)(?: (?:right )?now)?|(?:what are |show )?(?:the )?(?:opening|restaurant|kitchen|closing) hours(?: for it)?",
        value,
    ):
        return Question("hours", pos, basket)
    return None


def explain(q: Question, facts: Data, eta: int | None, *, multiple: bool = False) -> str:
    if q.topic == "formula":
        return f"I add the longest dish prep time to travel time. Travel uses straight-line distance at a simulated {TRAVEL_KMH} km/h, rounded up to a whole minute. It doesn't include traffic."
    if facts.get("is_open") is False:
        label = facts.get("availability", "Closed")
        if "Opens at" in label:
            return f"The kitchen is closed. It opens at {label.split('Opens at ')[-1]} IST."
        return "The kitchen is closed. I don't have a confirmed reopening time."
    if q.topic == "hours":
        if label := facts.get("availability"):
            time = label.split("Closes at ")[-1]
            if hours := facts.get("open_hours"):
                start = hours.split("-")[0]
                if q.hindi:
                    return f"Kitchen {start} IST par khulta hai aur {time} IST par band hoga."
                return f"The kitchen is open. It opens at {start} and closes at {time} (IST)."
            return (
                f"Kitchen khula hai. {time} IST par band hoga."
                if q.hindi
                else f"The kitchen is open and closes at {time} IST."
            )
        return "I couldn't verify this kitchen's hours. Would you like to refresh the menu?"
    city = facts.get("location_source") == "city_median"
    if q.topic == "distance":
        if (km := facts.get("distance_km")) is None:
            return "I couldn't verify the distance for that kitchen."
        point = "the city estimate" if city else "your saved delivery point"
        if q.hindi:
            return f"Seedhi doori lagbhag {km:g} km hai." + (
                " Yeh city estimate hai." if city else ""
            )
        return f"The kitchen is about {km:g} km from {point} in a straight line. Road distance can vary."
    if eta is None:
        return "I couldn't verify a delivery time. Which dish should I check?"
    prep, travel = facts.get("prep_minutes"), facts.get("travel_minutes")
    split = prep is not None and travel is not None and prep + travel == eta
    if q.hindi:
        reply = f"Lagbhag {eta} minute lagenge."
        if split:
            reply += f" {prep} minute taiyaari ke aur {travel} minute safar ke."
        return reply + (" Yeh city estimate hai." if city else "")
    reply = (
        f"Option {q.position} takes about {eta} minutes" if q.position else f"About {eta} minutes"
    )
    if split:
        reply += f" ({prep} min prep + {travel} min travel)"
    reply += "."
    if q.deadline is not None:
        fits = eta < q.deadline if q.strict else eta <= q.deadline
        reply += (
            " That estimate fits your time limit."
            if fits
            else " That estimate exceeds your time limit."
        )
    if split and multiple:
        reply += " The kitchen prepares items together, so the longest prep time counts once."
    if city:
        reply += " Travel uses an approximate point in your city."
    return reply


def tracking(order: Data, hindi: bool = False) -> str:
    status = order["status"]
    if status in {"CANCELLED", "DELIVERED"} or order.get("eta_minutes") is None:
        return "Order " + status.lower().replace("_", " ") + "."
    eta = order["eta_minutes"]
    if hindi:
        stage = {
            "PLACED": "place ho gaya hai",
            "ACCEPTED": "accept ho gaya hai",
            "PREPARING": "ban raha hai",
            "OUT_FOR_DELIVERY": "delivery ke liye nikal gaya hai",
        }[status]
        return f"Aapka order {stage}. Shuru ka estimate {eta} minute tha. Simulation order ke 2 minute 30 second baad poora hota hai."
    stage = {
        "PLACED": "Your order was placed",
        "ACCEPTED": "The kitchen accepted your order",
        "PREPARING": "The kitchen is preparing your food",
        "OUT_FOR_DELIVERY": "Your order is out for delivery",
    }[status]
    return f"{stage}. The original estimate was {eta} minutes. Simulated delivery is scheduled 2 min 30 sec after placement."
