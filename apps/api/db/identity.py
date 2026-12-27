"""Credential digests and actor context are scoped to a single database transaction."""

import hashlib
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe
from time import time
from typing import Any, Literal
from uuid import UUID, uuid4

from sqlalchemy import Connection, Engine, func, select, text, update
from sqlalchemy.dialects.postgresql import insert

from ..auth import Denied
from ..commerce.policy import distance, limits
from ..contracts import Evaluation, Profile
from .schema import cart_lines, carts, credentials, profiles, shared, threads, users

type Scope = Literal["session", "mcp"]
_TOKEN = re.compile(r"[a-zA-Z0-9_-]{43}")


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def bind_actor(conn: Connection, user_id: UUID, turn_id: UUID | None = None) -> None:
    if turn_id is not None:
        conn.execute(
            text(
                "select set_config('twiggy.actor_id',:id,true),"
                " set_config('twiggy.turn_id',:turn,true)"
            ),
            {"id": str(user_id), "turn": str(turn_id)},
        )
    else:
        conn.execute(text("select set_config('twiggy.actor_id',:id,true)"), {"id": str(user_id)})


def lock_memberships(conn: Connection, actor: UUID) -> None:
    # Avoid missing a concurrent join between scanning groups and saving the profile.
    conn.execute(
        text("select pg_advisory_xact_lock(hashtextextended(:actor, 8))"), {"actor": str(actor)}
    )


def bind_digest(conn: Connection, value: str) -> None:
    conn.execute(
        text("select set_config('twiggy.credential_digest',:digest,true)"), {"digest": value}
    )


def _revoke(conn: Connection, token: str | None) -> None:
    if not token or not _TOKEN.fullmatch(token):
        return
    value = digest(token)
    bind_digest(conn, value)
    conn.execute(
        update(credentials)
        .where(
            credentials.c.digest == value,
            credentials.c.scope == "session",
            credentials.c.revoked_at.is_(None),
        )
        .values(revoked_at=func.statement_timestamp())
    )


def _issue(conn: Connection, actor: UUID, scope: Scope, expires_at: datetime) -> str:
    token = token_urlsafe(32)
    conn.execute(
        insert(carts).values(user_id=actor).on_conflict_do_nothing(index_elements=[carts.c.user_id])
    )
    conn.execute(
        insert(credentials).values(
            user_id=actor,
            scope=scope,
            digest=digest(token),
            expires_at=expires_at,
        )
    )
    return token


@dataclass
class ProfileView:
    data: dict[str, Any]
    notice: Literal["estimated", "distant"] | None = None
    adjusted: bool = False


def _profile(conn: Connection, actor: UUID) -> ProfileView | None:
    row = conn.execute(select(profiles).where(profiles.c.user_id == actor)).mappings().one_or_none()
    if row is None:
        return None
    center = _city_point(conn, row.city)
    point = estimated_point(dict(row), center)
    view = ProfileView(
        {
            "city": row.city,
            "diet": row.diet,
            "allergens": row.allergens,
            "budget": None if row.budget_paise is None else row.budget_paise / 100,
            "address": row.address,
            "latitude": point["latitude"],
            "longitude": point["longitude"],
            "locationSource": point["location_source"],
        }
    )
    if point["location_source"] == "city_median":
        view.notice = "estimated"
        view.adjusted = row.location_source == "address" and any(
            row[k] != point[k] for k in ("latitude", "longitude")
        )
    elif center is not None and distance(point, dict(center)) >= 40:
        view.notice = "distant"
    return view


def _city_point(conn: Connection, city: str) -> Any:
    return (
        conn.execute(
            text("""
                select round(percentile_cont(0.5) within group (order by latitude)::numeric,6)::float8 latitude,
                       round(percentile_cont(0.5) within group (order by longitude)::numeric,6)::float8 longitude
                from twiggy.restaurants where city=cast(:city as twiggy.city) having count(*)=20
            """),
            {"city": city},
        )
        .mappings()
        .one_or_none()
    )


def delivery_profile(conn: Connection, profile: dict[str, Any]) -> dict[str, Any]:
    """Use the same estimate as a new web profile for remote legacy coordinates.

    Addresses and stored coordinates are untouched on read. The 100 km guard
    leaves local points alone (all six menu clusters are within 14 km).
    """
    return estimated_point(profile, _city_point(conn, profile["city"]))


def estimated_point(profile: dict[str, Any], center: Any) -> dict[str, Any]:
    if center is not None and (
        profile.get("location_source") == "city_median"
        or all(profile[k] == center[k] for k in ("latitude", "longitude"))
        or distance(profile, dict(center)) > 100
    ):
        return {
            **profile,
            "latitude": center["latitude"],
            "longitude": center["longitude"],
            "location_source": "city_median",
        }
    return profile


class IdentityStore:
    def __init__(self, engine: Engine):
        self.engine = engine

    def mint_evaluation(self, data: Evaluation) -> str | None:
        actor = uuid4()
        with self.engine.begin() as conn:
            point = _city_point(conn, data.city)
            if point is None:
                return None
            bind_actor(conn, actor)
            conn.execute(insert(users).values(id=actor, kind="evaluation"))
            conn.execute(
                insert(profiles).values(
                    user_id=actor,
                    city=data.city,
                    diet=data.diet,
                    allergens=data.allergens,
                    budget_paise=data.paise,
                    latitude=point["latitude"],
                    longitude=point["longitude"],
                    address=None,
                    location_source="city_median",
                )
            )
            return _issue(
                conn,
                actor,
                "mcp",
                conn.execute(select(func.clock_timestamp())).scalar_one() + timedelta(hours=24),
            )

    def mint_session(
        self,
        actor: UUID,
        upstream_expiry: int,
        old: str | None,
        first_name: str | None = None,
        last_name: str | None = None,
    ) -> tuple[str, int] | None:
        deadline = min(upstream_expiry, time() + 3600)
        if deadline - time() < 1:
            return None
        with self.engine.begin() as conn:
            bind_actor(conn, actor)
            conn.execute(
                insert(users)
                .values(id=actor, kind="web", first_name=first_name, last_name=last_name)
                .on_conflict_do_nothing(index_elements=[users.c.id])
            )
            if conn.scalar(select(users.c.kind).where(users.c.id == actor)) != "web":
                raise RuntimeError("Conflicting account type")
            if first_name is not None or last_name is not None:
                conn.execute(
                    update(users)
                    .where(users.c.id == actor)
                    .values(
                        first_name=func.coalesce(users.c.first_name, first_name),
                        last_name=func.coalesce(users.c.last_name, last_name),
                    )
                )
            token = _issue(conn, actor, "session", datetime.fromtimestamp(deadline, UTC))
            _revoke(conn, old)
            seconds = int(deadline - time())
            if seconds < 1:
                conn.rollback()
                return None
            return token, seconds

    def _resolve(self, token: str | None, scope: Scope) -> UUID | None:
        if not token or not _TOKEN.fullmatch(token):
            return None
        value = digest(token)
        with self.engine.begin() as conn:
            bind_digest(conn, value)
            return conn.scalar(
                select(credentials.c.user_id).where(
                    credentials.c.digest == value,
                    credentials.c.scope == scope,
                    credentials.c.revoked_at.is_(None),
                    credentials.c.expires_at > func.statement_timestamp(),
                )
            )

    def resolve_session(self, token: str | None) -> UUID | None:
        return self._resolve(token, "session")

    def resolve_bearer(self, header: str | None) -> UUID | None:
        if header is None or header[:7].lower() != "bearer ":
            return None
        return self._resolve(header[7:], "mcp")

    def logout(self, token: str | None) -> None:
        with self.engine.begin() as conn:
            _revoke(conn, token)

    def read_profile(self, actor: UUID) -> ProfileView | None:
        with self.engine.begin() as conn:
            bind_actor(conn, actor)
            return _profile(conn, actor)

    def save_profile(self, actor: UUID, data: Profile) -> ProfileView | None:
        with self.engine.begin() as conn:
            bind_actor(conn, actor)
            lock_memberships(conn, actor)
            groups = (
                conn.execute(
                    select(shared)
                    .where(~shared.c.closed, shared.c.members.op("?")(str(actor)))
                    .order_by(shared.c.cart_id)
                    .with_for_update()
                )
                .mappings()
                .all()
            )
            cart = (
                conn.execute(select(carts).where(carts.c.user_id == actor).with_for_update())
                .mappings()
                .one()
            )
            fields = data.model_dump(exclude={"budget", "use_city_estimate"}) | {
                "budget_paise": data.paise,
                "location_source": "address",
            }
            # Web profiles keep their delivery address. Only the distance calculation
            # uses a city estimate when the customer hasn't supplied a point.
            previous = _profile(conn, actor)
            if data.latitude is None:
                point = previous.data if previous and not data.use_city_estimate else None
                if not point or point["city"] != data.city or point["address"] != data.address:
                    point = _city_point(conn, data.city)
                if point is None:
                    return None
                fields.update(latitude=point["latitude"], longitude=point["longitude"])
            else:
                # The storage constraint pairs an address with the "address" source.
                # Derive the effective ETA source separately on every read.
                resolved = delivery_profile(conn, fields)
                fields.update(latitude=resolved["latitude"], longitude=resolved["longitude"])
            conn.execute(
                insert(profiles)
                .values(user_id=actor, **fields)
                .on_conflict_do_update(
                    index_elements=[profiles.c.user_id],
                    set_=fields | {"updated_at": func.statement_timestamp()},
                )
            )
            for group in groups:
                # A guest's budget limits only their contribution. The owner's sets the cap.
                member_profile = dict(fields)
                if group["user_id"] != actor:
                    member_profile["budget_paise"] = group["rules"].get("cap_paise")
                strict = limits(member_profile, group["rules"], {})
                conn.execute(
                    update(shared)
                    .where(shared.c.cart_id == group["cart_id"])
                    .values(
                        revision=group["revision"] + 1,
                        rules=dict(
                            diet=strict.diet, excluded=strict.excluded, cap_paise=strict.cap_paise
                        ),
                    )
                )
            # Match the Phase 4 profile write. A stricter profile can block existing items.
            # Never loosen a populated cart or allow its old preview to survive.
            populated = conn.scalar(
                select(cart_lines.c.dish_id).where(cart_lines.c.user_id == actor).limit(1)
            )
            if populated:
                if cart.diet is None:
                    raise RuntimeError("Missing cart restrictions")
                rules = limits(fields, dict(cart), {})
                conn.execute(
                    update(carts)
                    .where(carts.c.user_id == actor)
                    .values(
                        revision=cart.revision + 1,
                        diet=rules.diet,
                        excluded=rules.excluded,
                        cap_paise=rules.cap_paise,
                    )
                )
            elif cart.diet is not None or cart.cap_paise is not None:
                raise RuntimeError("Unexpected restrictions on empty cart")
            elif previous is not None:
                # A menu is bound to the profile used to quote it, even before
                # the first item is added. Invalidate stale selections across tabs.
                conn.execute(
                    update(carts).where(carts.c.user_id == actor).values(revision=cart.revision + 1)
                )
            result = _profile(conn, actor)
            if result is None:
                raise RuntimeError("Missing profile")
            if previous is not None and any(
                previous.data[k] != result.data[k]
                for k in ("city", "diet", "allergens", "budget", "latitude", "longitude")
            ):
                thread = (
                    conn.execute(
                        select(threads, func.clock_timestamp().label("now"))
                        .where(threads.c.user_id == actor)
                        .with_for_update()
                    )
                    .mappings()
                    .one_or_none()
                )
                if thread:
                    if thread["active"] and thread["lease_until"] > thread["now"]:
                        raise Denied(409, "REFRESH_CHAT")
                    # Reset chat history and filters for the new profile while keeping
                    # durable order receipts and any uncertain-placement recovery key.
                    kept = {
                        k: v
                        for k, v in thread["data"].items()
                        if k in {"orders", "recent", "uncertain"}
                    }
                    conn.execute(
                        update(threads)
                        .where(threads.c.user_id == actor)
                        .values(
                            active=None,
                            lease_until=None,
                            revision=threads.c.revision + 1,
                            data=kept,
                        )
                    )
            if data.latitude is not None:
                result.adjusted = (
                    any(result.data[k] != getattr(data, k) for k in ("latitude", "longitude"))
                    and result.notice == "estimated"
                )
            return result
