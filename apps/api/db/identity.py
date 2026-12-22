"""Credential digests and actor context are scoped to a single database transaction."""

import hashlib
import re
from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe
from time import time
from typing import Any, Literal
from uuid import UUID, uuid4

from sqlalchemy import Connection, Engine, func, select, text, update
from sqlalchemy.dialects.postgresql import insert

from ..commerce.policy import limits
from ..contracts import Evaluation, Profile
from .schema import cart_lines, carts, credentials, profiles, shared, users

type Scope = Literal["session", "mcp"]
_TOKEN = re.compile(r"[a-zA-Z0-9_-]{43}")


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def bind_actor(conn: Connection, user_id: UUID) -> None:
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


def _profile(conn: Connection, actor: UUID) -> dict[str, Any] | None:
    row = conn.execute(select(profiles).where(profiles.c.user_id == actor)).mappings().one_or_none()
    if row is None:
        return None
    return {
        "city": row.city,
        "diet": row.diet,
        "allergens": row.allergens,
        "budget": row.budget_paise / 100,
        "address": row.address,
        "latitude": row.latitude,
        "longitude": row.longitude,
        "locationSource": row.location_source,
    }


class IdentityStore:
    def __init__(self, engine: Engine):
        self.engine = engine

    def mint_evaluation(self, data: Evaluation) -> str | None:
        actor = uuid4()
        with self.engine.begin() as conn:
            point = conn.execute(
                text("""
                select round(percentile_cont(0.5) within group (order by latitude)::numeric,6)::float8 latitude,
                       round(percentile_cont(0.5) within group (order by longitude)::numeric,6)::float8 longitude
                from twiggy.restaurants where city=cast(:city as twiggy.city) having count(*)=20
            """),
                {"city": data.city},
            ).one_or_none()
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
                    latitude=point.latitude,
                    longitude=point.longitude,
                    address=None,
                    location_source="city_median",
                )
            )
            return _issue(conn, actor, "mcp", datetime.now(UTC) + timedelta(hours=24))

    def mint_session(
        self, actor: UUID, upstream_expiry: int, old: str | None
    ) -> tuple[str, int] | None:
        deadline = min(upstream_expiry, time() + 3600)
        if deadline - time() < 1:
            return None
        with self.engine.begin() as conn:
            bind_actor(conn, actor)
            conn.execute(
                insert(users)
                .values(id=actor, kind="web")
                .on_conflict_do_nothing(index_elements=[users.c.id])
            )
            if conn.scalar(select(users.c.kind).where(users.c.id == actor)) != "web":
                raise RuntimeError("Conflicting account type")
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

    def read_profile(self, actor: UUID) -> dict[str, Any] | None:
        with self.engine.begin() as conn:
            bind_actor(conn, actor)
            return _profile(conn, actor)

    def save_profile(self, actor: UUID, data: Profile) -> dict[str, Any]:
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
            fields = data.model_dump(exclude={"budget"}) | {
                "budget_paise": data.paise,
                "location_source": "address",
            }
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
                    member_profile["budget_paise"] = group["rules"]["cap_paise"]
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
                if cart.diet is None or cart.cap_paise is None:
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
            result = _profile(conn, actor)
            if result is None:
                raise RuntimeError("Missing profile")
            return result
