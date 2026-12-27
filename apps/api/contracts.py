import re
from decimal import Decimal
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

type City = Literal["Bengaluru", "Chennai", "Delhi", "Hyderabad", "Mumbai", "Pune"]
type Diet = Literal["veg", "jain", "eggetarian", "nonveg"]
TRAVEL_KMH = 18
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


class _BaseProfile(Input):
    city: City
    diet: Diet
    allergens: list[str] = Field(max_length=32)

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


def _validate_money(value: object) -> Decimal:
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


class Evaluation(_BaseProfile):
    budget: Decimal

    @field_validator("budget", mode="before")
    @classmethod
    def money(cls, value: object) -> Decimal:
        return _validate_money(value)

    @property
    def paise(self) -> int:
        return int(self.budget * 100)


class Profile(_BaseProfile):
    budget: Decimal | None = None
    address: str = Field(min_length=1, max_length=400)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    use_city_estimate: bool = False

    @field_validator("budget", mode="before")
    @classmethod
    def optional_money(cls, value: object) -> Decimal | None:
        return None if value is None else _validate_money(value)

    @property
    def paise(self) -> int | None:
        return None if self.budget is None else int(self.budget * 100)

    @model_validator(mode="after")
    def coordinate_pair(self) -> Self:
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Provide both coordinates or neither")
        if self.use_city_estimate and self.latitude is not None:
            raise ValueError("Choose a delivery point or the city estimate")
        return self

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


def _clean_name(value: object) -> object:
    if isinstance(value, str):
        value = value.strip()
        if not value or "\0" in value or len(value) > 80:
            raise ValueError("Invalid name")
    return value


class Signup(Login):
    first_name: str | None = Field(default=None, min_length=1, max_length=80)
    last_name: str | None = Field(default=None, min_length=1, max_length=80)

    @field_validator("first_name", "last_name", mode="before")
    @classmethod
    def clean_name(cls, value: object) -> object:
        return _clean_name(value)

    @field_validator("password")
    @classmethod
    def check_password(cls, value: str) -> str:
        if len(value.encode()) > 72:
            raise ValueError("Invalid length")
        if (
            len(re.findall(r"[A-Za-z]", value)) < 5
            or len(re.findall(r"[0-9]", value)) < 2
            or not re.search(r"[^A-Za-z0-9\s]", value)
        ):
            raise ValueError("Password must include 5 letters, 2 numbers, and 1 symbol")
        return value


class Confirmation(Email):
    code: str = Field(pattern=r"^[0-9]{6,10}$")
