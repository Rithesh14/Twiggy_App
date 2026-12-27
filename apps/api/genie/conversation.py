"""Read-only conversational wording. Never construct a write or approval from it."""

import re

_DURATION = re.compile(r"\b(\d+)\s*(h(?:ou)?rs?|h|min(?:ute)?s?|m)\b")


def normalize_durations(text: str) -> str:
    """Keep time units explicit so an hour limit cannot become a price ceiling."""
    text = re.sub(r"\bhalf (?:an |a )?hour\b", "30 minutes", text)
    text = re.sub(r"\b(?:an|one) hour\b", "60 minutes", text)

    def minutes(m: re.Match[str]) -> str:
        amount = int(m[1]) * (60 if m[2].startswith("h") else 1)
        return f"{amount} minutes"

    return _DURATION.sub(minutes, text)


def has_duration(text: str) -> bool:
    return bool(_DURATION.search(normalize_durations(text.lower())))


def discovery(value: str) -> str:
    """Convert a question into search language, retaining any stated conditions."""
    if re.fullmatch(
        r"(?:(?:i'm|i am|feeling) (?:really )?(?:hungry|starving)[.,!]? ?)?"
        r"(?:(?:what's|what is) (?:good|popular|available)(?: (?:today|now|here))?|what do you recommend)?",
        value,
    ):
        return "show food" if value else value
    value = re.sub(
        r"^(?:what can (?:i|we) (?:get|eat|have|order)|what can you (?:deliver|suggest)|what(?:'s| is) available|what (?:food|dishes) can i get)\b",
        "show",
        value,
    )
    # A switch may start a fresh search but must never turn into an imperative.
    if m := re.fullmatch(
        r"(?:actually,? )?(?:i want|i'd like|i would like|show me|find me) (.+?) instead", value
    ):
        value = "show " + m[1]
    value = re.sub(
        r"^actually,? (?=(?:under|below|up to|at most|within|less than) )", "i mean ", value
    )
    value = re.sub(r"^actually,? (?=(?:i want|i'd like|show|find) )", "", value)
    if re.fullmatch(
        r"(?:make sure (?:it's|it is) )?(?:not too spicy|not very spicy|less spicy)(?: please)?",
        value,
    ):
        return "mild"
    if m := re.fullmatch(
        r"(?:only |just )?(mild|spicy|veg|vegetarian|jain)(?: ones?| options)(?: please)?", value
    ):
        return m[1]
    # Preserve the ingredient when separating a declaration from its search.
    value = re.sub(
        r"^i(?:'m| am) allergic to ([\w -]+)[.,] (?:show|find|suggest)(?: me)? (.+)$",
        r"show \2 without \1",
        value,
    )
    return value


def food_words(value: str) -> str:
    value = re.sub(
        r"\b(?:something sweet|sweet dishes|sweets|desserts?)(?: after (?:lunch|dinner))?\b",
        "desserts",
        value,
    )
    return value


def hearty(label: str) -> bool:
    """A menu-name preference only. The source supplies no portion or nutrition data."""
    return bool(
        re.search(
            r"\b(?:biryani|thali|rice|khichdi|paratha|meal|combo|dosa|noodles)\b", label, re.I
        )
    )
