import re
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

type City = Literal["Bengaluru", "Chennai", "Delhi", "Hyderabad", "Mumbai", "Pune"]
type Diet = Literal["veg", "jain", "eggetarian", "nonveg"]
DIETS: tuple[Diet, ...] = ("jain", "veg", "eggetarian", "nonveg")
TAGS = {"dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"}
ALIASES = {
    "milk": "dairy",
    "eggs": "egg",
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "moongfali": "peanut",
    "mungfali": "peanut",
    "soya": "soy",
    "tree_nuts": "tree_nut",
}


class Input(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)


class Evaluation(Input):
    city: City
    diet: Diet
    allergens: list[str] = Field(max_length=32)
    budget: Decimal

    @field_validator("allergens")
    @classmethod
    def normalize(cls, labels: list[str]) -> list[str]:
        result: set[str] = set()
        for raw in labels:
            key = re.sub(r"[ -]+", "_", raw.strip().lower())
            tag = ALIASES.get(key, key)
            if len(raw.strip()) > 64 or tag not in TAGS:
                raise ValueError("Unknown exclusion")
            result.add(tag)
        return sorted(result)

    @field_validator("budget", mode="before")
    @classmethod
    def money(cls, value: object) -> Decimal:
        if type(value) is int:
            value = Decimal(value)
        if (
            not isinstance(value, Decimal)
            or not value.is_finite()
            or not 0 <= value <= Decimal("21474836.47")
        ):
            raise ValueError("Invalid INR amount")
        if not value:
            return Decimal(0)
        parts = value.as_tuple()
        if (
            isinstance(parts.exponent, int)
            and parts.exponent < -2
            and any(parts.digits[parts.exponent + 2 :])
        ):
            raise ValueError("Sub-paise amount")
        return value

    @property
    def paise(self) -> int:
        return int(self.budget * 100)


class Profile(Evaluation):
    address: str = Field(min_length=1, max_length=400)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)

    @field_validator("address", mode="before")
    @classmethod
    def clean(cls, value: object) -> object:
        if isinstance(value, str):
            value = value.strip()
            if "\0" in value or len(value.encode("utf-16-le")) > 800:
                raise ValueError("Invalid address")
        return value


class Email(Input):
    email: str = Field(
        pattern=r"^(?:[A-Za-z0-9_'+\-]+\.)*[A-Za-z0-9_'+\-]*[A-Za-z0-9_+\-]@(?:[A-Za-z0-9][A-Za-z0-9\-]*\.)+[A-Za-z]{2,}$",
        max_length=254,
    )


class Login(Email):
    password: str = Field(min_length=1, max_length=72)

    @field_validator("password")
    @classmethod
    def login_length(cls, value: str) -> str:
        # Match JavaScript's string length for existing accounts.
        if len(value.encode("utf-16-le")) > 144:
            raise ValueError("Invalid length")
        return value


class Signup(Login):
    @field_validator("password")
    @classmethod
    def limit_bytes(cls, value: str) -> str:
        if len(value.encode("utf-16-le")) < 24 or len(value.encode()) > 72:
            raise ValueError("Invalid length")
        return value


class Confirmation(Email):
    code: str = Field(pattern=r"^[0-9]{6,10}$")
