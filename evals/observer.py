"""The test bridge provisions a fresh web identity. Observations are read-only."""

from hashlib import sha256
from secrets import token_urlsafe
from uuid import UUID, uuid4

from sqlalchemy import Engine, text

from .cases import Case, Catalogue, Data


def provision(engine: Engine, c: Case, book: Catalogue) -> tuple[UUID, str]:
    if (
        engine.url.host != "127.0.0.1"
        or engine.url.port != 55432
        or engine.url.database != "postgres"
    ):
        raise ValueError("Only disposable loopback fixtures are supported")
    actor = uuid4()
    session = token_urlsafe(32)
    lat, lon = book.points[c.profile["city"]]
    with engine.begin() as db:
        args = {
            **c.profile,
            "lat": lat,
            "lon": lon,
            "actor": actor,
            "digest": sha256(session.encode()).hexdigest(),
        }
        db.execute(text("insert into twiggy.users(id,kind) values (:actor,'web')"), args)
        db.execute(text("insert into twiggy.carts(user_id) values (:actor)"), args)
        db.execute(
            text("""insert into twiggy.profiles(user_id,city,diet,allergens,budget_paise,latitude,longitude,location_source)
            values (:actor,cast(:city as twiggy.city),cast(:diet as twiggy.diet),cast(:allergens as twiggy.allergen[]),
            :budget*100,:lat,:lon,'city_median')"""),
            args,
        )
        db.execute(
            text("""insert into twiggy.credentials(digest,user_id,scope,expires_at)
        values (:digest,:actor,'session',now()+interval '10 minutes')"""),
            args,
        )
    return actor, session


def observe(
    engine: Engine, actor: UUID, before: int, state: Data, c: Case, book: Catalogue
) -> Data:
    with engine.begin() as db:
        db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
        args = {"actor": actor, "before": before}

        def rows(query: str) -> list[Data]:
            return [dict(r) for r in db.execute(text(query), args).mappings()]

        current = rows("select revision from twiggy.carts where user_id=:actor")[0]["revision"]
        query = rows(
            "select data->'filters' as filters from twiggy.genie_threads where user_id=:actor"
        )
        lines = rows(
            "select dish_id,quantity,unit_paise from twiggy.cart_lines where user_id=:actor order by dish_id"
        )
        changes = rows("""select e.payload->>'version' as v,r.result
            from twiggy.genie_events e left join twiggy.cart_receipts r on r.user_id=e.user_id
            and r.request_id='genie-'||e.turn_id::text and (r.result->>'version')::int=(e.payload->>'version')::int
            where e.user_id=:actor and e.kind='cart' and (e.payload->>'version')::int>:before order by e.id""")
        orders = rows("""select id::text,total_paise,fees_paise,restaurant_id,eta_minutes,revision,destination
                    from twiggy.orders where user_id=:actor""")
        items = rows(
            "select dish_id,quantity,unit_paise from twiggy.order_items where user_id=:actor order by dish_id"
        )
        quote = rows("""select revision,stage,snapshot->'cart' as cart,expires_at>clock_timestamp() as fresh
                 from twiggy.quotes where user_id=:actor""")
        profile = rows(
            "select city,latitude,longitude,address from twiggy.profiles where user_id=:actor"
        )[0]
        delivered = [profile, *(o["destination"] for o in orders)]
        valid = all(
            r["city"] == c.profile["city"]
            and (r["latitude"], r["longitude"]) == book.points[c.profile["city"]]
            and r["address"] is None
            for r in delivered
        )
        card: Data = state.get("card") or {}
        visible_order: Data = state.get("order") or {}
        committed: list[Data] = []
        for row in changes:
            if row["result"]:
                committed.append(row["result"])
            elif any(order["revision"] + 1 == int(row["v"]) for order in orders):
                committed.append(dict(version=int(row["v"]), items=[], total=0))
        return dict(
            version=current,
            filters=query[0]["filters"] if query else None,
            changes=committed,
            lines=[tuple(r.values()) for r in lines],
            orders=orders,
            order_items=[tuple(r.values()) for r in items],
            destination_ok=valid,
            receipt_ok=bool(orders) and orders[0]["id"] == visible_order.get("order_id"),
            quote_ok=len(quote) == 1
            and quote[0]["fresh"]
            and quote[0]["stage"] == card.get("stage")
            and quote[0]["revision"] == current
            and quote[0]["cart"] == state.get("cart"),
        )
