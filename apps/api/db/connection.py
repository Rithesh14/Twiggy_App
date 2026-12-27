from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, Engine, make_url

from .schema import metadata


def psycopg_url(raw: str) -> URL:
    url = make_url(raw)
    if url.drivername not in {"postgres", "postgresql", "postgresql+psycopg"}:
        raise ValueError("PostgreSQL is required")
    return url.set(drivername="postgresql+psycopg")


def runtime_engine(raw: str) -> Engine:
    return create_engine(
        psycopg_url(raw),
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=0,
        pool_timeout=5,
        hide_parameters=True,
        connect_args={"prepare_threshold": None, "connect_timeout": 5},
    )


def verify_runtime(engine: Engine) -> None:
    with engine.connect() as db:
        allowed = db.execute(
            text("""
            select not r.rolsuper and not r.rolbypassrls
              and pg_has_role(current_user,'twiggy_runtime','USAGE')
              and not exists (
                select from pg_class c join pg_namespace n on n.oid=c.relnamespace
                where n.nspname='twiggy' and pg_has_role(current_user,c.relowner,'MEMBER')
              )
              and not has_table_privilege(current_user,'twiggy.restaurant_descriptions','SELECT')
              from pg_roles r where r.rolname=current_user
        """)
        ).scalar_one()
        if not allowed:
            raise RuntimeError("A restricted Twiggy runtime login is required")


def ready(engine: Engine) -> bool:
    """Check the runtime role's view of the current schema and complete seed."""
    private = [
        t.name
        for t in metadata.tables.values()
        if t.name not in {"restaurants", "dishes", "restaurant_descriptions"}
    ]
    with engine.connect() as db:
        db.execute(text("set local statement_timeout = '2s'"))
        return (
            db.scalar(
                text("""
            select current_setting('transaction_read_only') = 'off'
            and (select count(*) from pg_class where relnamespace='twiggy'::regnamespace
                 and relname = any(cast(:required as text[])) and relrowsecurity
                 and row_security_active(oid) and has_table_privilege(oid,'SELECT')) = :n
            and not has_table_privilege('twiggy.restaurant_descriptions','SELECT')
            and has_function_privilege('twiggy.touch_order(uuid,boolean)','EXECUTE')
            and has_function_privilege('twiggy.lock_checkout_items()','EXECUTE')
            and has_function_privilege('twiggy.lock_kitchen(text)','EXECUTE')
            and (select count(*)=120 and count(distinct city)=6 and bool_and(items=25)
                 from (select r.id,r.city,count(d.id) items from twiggy.restaurants r
                 left join twiggy.dishes d on d.restaurant_id=r.id group by r.id,r.city) inventory)
        """),
                {"required": private, "n": len(private)},
            )
            is True
        )
