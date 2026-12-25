"""SQLAlchemy Core mappings. The audited SQL migrations own checks, policies and routines."""

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    Double,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    MetaData,
    Table,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy import Enum as ENUM
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TIMESTAMP, UUID

metadata = MetaData(schema="twiggy")
city = ENUM(
    "Bengaluru", "Chennai", "Delhi", "Hyderabad", "Mumbai", "Pune", name="city", schema="twiggy"
)
diet = ENUM("veg", "jain", "eggetarian", "nonveg", name="diet", schema="twiggy")
allergen = ENUM(
    "dairy",
    "egg",
    "gluten",
    "peanut",
    "shellfish",
    "soy",
    "tree_nut",
    name="allergen",
    schema="twiggy",
)
location = ENUM("address", "city_median", name="location_source", schema="twiggy")
kind = ENUM("web", "evaluation", name="identity_kind", schema="twiggy")
scope = ENUM("session", "mcp", name="credential_scope", schema="twiggy")
food = ENUM("veg", "egg", "nonveg", name="food", schema="twiggy")
status = ENUM(
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
    "CANCELLED",
    name="order_state",
    schema="twiggy",
)
timestamp = TIMESTAMP(timezone=True)
instant = TIMESTAMP(timezone=True, precision=3)


def created():
    return Column("created_at", timestamp, nullable=False, server_default=text("now()"))


def owner(pk: bool = False):
    return Column(
        "user_id", UUID, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, primary_key=pk
    )


def point():
    return (Column("latitude", Double, nullable=False), Column("longitude", Double, nullable=False))


def order_fk():
    return ForeignKeyConstraint(
        ["user_id", "order_id"], ["orders.user_id", "orders.id"], ondelete="CASCADE"
    )


users = Table(
    "users",
    metadata,
    Column("id", UUID, primary_key=True),
    Column("kind", kind, nullable=False),
    Column("first_name", Text),
    Column("last_name", Text),
    created(),
)
profiles = Table(
    "profiles",
    metadata,
    owner(True),
    Column("city", city, nullable=False),
    Column("diet", diet, nullable=False),
    Column("allergens", ARRAY(allergen), nullable=False),
    Column("budget_paise", Integer),
    Column("address", Text),
    *point(),
    Column("location_source", location, nullable=False),
    Column("updated_at", timestamp, nullable=False, server_default=text("now()")),
)
credentials = Table(
    "credentials",
    metadata,
    Column("digest", Text, primary_key=True),
    owner(),
    Column("scope", scope, nullable=False),
    created(),
    Column("expires_at", timestamp, nullable=False),
    Column("revoked_at", timestamp),
    Index("credentials_user_id_idx", "user_id"),
)
carts = Table(
    "carts",
    metadata,
    owner(True),
    Column("revision", Integer, nullable=False, server_default=text("0")),
    created(),
    Column("cart_id", UUID, unique=True, nullable=False, server_default=text("gen_random_uuid()")),
    Column("diet", diet),
    Column("excluded", ARRAY(allergen), nullable=False, server_default=text("'{}'")),
    Column("cap_paise", Integer),
    Column("eta_limit", Integer),
)
restaurants = Table(
    "restaurants",
    metadata,
    Column("id", Text, primary_key=True),
    Column("name", Text, nullable=False),
    Column("city", city, nullable=False),
    Column("cuisine", Text, nullable=False),
    *point(),
    Column("rating", Double, nullable=False),
    Column("open_hours", Text, nullable=False),
    Column("is_open", Boolean, nullable=False),
    Column("price_band", Integer, nullable=False),
    Index("restaurants_city_idx", "city"),
)
descriptions = Table(
    "restaurant_descriptions",
    metadata,
    Column(
        "restaurant_id", Text, ForeignKey("restaurants.id", ondelete="CASCADE"), primary_key=True
    ),
    Column("raw", Text, nullable=False),
)
dishes = Table(
    "dishes",
    metadata,
    Column("id", Text, primary_key=True),
    Column("restaurant_id", Text, ForeignKey("restaurants.id"), nullable=False),
    Column("name", Text, nullable=False),
    Column("veg_type", food, nullable=False),
    Column("jain_friendly", Boolean, nullable=False),
    Column("spice_level", Integer, nullable=False),
    Column("allergens", ARRAY(allergen), nullable=False),
    Column("price_paise", Integer, nullable=False),
    Column("prep_minutes", Integer, nullable=False),
    Column("rating", Double, nullable=False),
    Index("dishes_restaurant_id_idx", "restaurant_id"),
)
cart_lines = Table(
    "cart_lines",
    metadata,
    Column("user_id", UUID, ForeignKey("carts.user_id", ondelete="CASCADE"), primary_key=True),
    Column("dish_id", Text, ForeignKey("dishes.id"), primary_key=True),
    Column("quantity", Integer, nullable=False),
    Column("unit_paise", Integer, nullable=False),
    Column("min_spice", Integer, nullable=False),
    Column("max_spice", Integer, nullable=False),
)
cart_receipts = Table(
    "cart_receipts",
    metadata,
    Column("user_id", UUID, ForeignKey("carts.user_id", ondelete="CASCADE"), primary_key=True),
    Column("request_id", Text, primary_key=True),
    Column("fingerprint", Text, nullable=False),
    Column("result", JSONB, nullable=False),
    created(),
)
quotes = Table(
    "quotes",
    metadata,
    owner(True),
    Column("family", UUID, unique=True, nullable=False),
    Column("digest", Text, unique=True, nullable=False),
    Column("revision", Integer, nullable=False),
    Column("stage", Integer, nullable=False),
    Column("expires_at", instant, nullable=False),
    Column("constraints", JSONB, nullable=False),
    Column("snapshot", JSONB, nullable=False),
    Column("fingerprint", Text, nullable=False),
)
orders = Table(
    "orders",
    metadata,
    Column("id", UUID, primary_key=True, server_default=text("gen_random_uuid()")),
    owner(),
    Column("family", UUID, unique=True, nullable=False),
    Column("cart_id", UUID, nullable=False),
    Column("revision", Integer, nullable=False),
    Column("restaurant_id", Text, nullable=False),
    Column("total_paise", Integer, nullable=False),
    Column("fees_paise", Integer, nullable=False),
    Column("eta_minutes", Integer, nullable=False),
    Column("destination", JSONB, nullable=False),
    Column("constraints", JSONB, nullable=False),
    Column("status", status, nullable=False),
    Column("placed_at", instant, nullable=False),
    Column("updated_at", instant, nullable=False),
    Column("next_due_at", instant),
    UniqueConstraint("cart_id", "revision"),
    UniqueConstraint("user_id", "id"),
    Index("orders_due_idx", "next_due_at", postgresql_where=text("next_due_at is not null")),
)
order_items = Table(
    "order_items",
    metadata,
    Column("user_id", UUID, nullable=False),
    Column("order_id", UUID, primary_key=True),
    Column("dish_id", Text, primary_key=True),
    Column("name", Text, nullable=False),
    Column("quantity", Integer, nullable=False),
    Column("unit_paise", Integer, nullable=False),
    order_fk(),
)
order_events = Table(
    "order_events",
    metadata,
    Column("user_id", UUID, nullable=False),
    Column("order_id", UUID, primary_key=True),
    Column("seq", Integer, primary_key=True),
    Column("status", status, nullable=False),
    Column("at", instant, nullable=False),
    UniqueConstraint("order_id", "status"),
    order_fk(),
)
placement_attempts = Table(
    "placement_attempts",
    metadata,
    owner(True),
    Column("digest", Text, primary_key=True),
    Column("request_key", Text),
    Column("order_id", UUID),
    created(),
    UniqueConstraint("user_id", "request_key"),
    order_fk(),
)

threads = Table(
    "genie_threads",
    metadata,
    owner(True),
    Column("revision", Integer, nullable=False),
    Column("data", JSONB, nullable=False),
    Column("active", UUID),
    Column("lease_until", timestamp),
)
turns = Table("genie_turns", metadata, owner(True), Column("turn_id", UUID, primary_key=True))
events = Table(
    "genie_events",
    metadata,
    Column("id", BigInteger, Identity(always=True), primary_key=True),
    owner(),
    Column("kind", Text, nullable=False),
    Column("payload", JSONB, nullable=False),
    Column("turn_id", UUID),
    Index("genie_events_owner", "user_id", "id"),
)

memory = Table(
    "memory_settings",
    metadata,
    owner(True),
    Column("enabled", Boolean, nullable=False),
    Column("cleared_at", timestamp),
)
shared = Table(
    "shared_carts",
    metadata,
    Column("cart_id", UUID, primary_key=True),
    owner(),
    Column("restaurant_id", Text, ForeignKey("restaurants.id"), nullable=False),
    Column("revision", Integer, nullable=False),
    Column("members", JSONB, nullable=False),
    Column("rules", JSONB, nullable=False),
    Column("invite_hash", Text, unique=True),
    Column("expires_at", timestamp, nullable=False),
    Column("order_id", UUID),
    Column("closed", Boolean, nullable=False),
)
