"""Adopt the complete Drizzle history or replay its six immutable SQL files once."""

from hashlib import sha256
from pathlib import Path

from alembic import op
from sqlalchemy import text

revision = "phase4"
down_revision = None
branch_labels = None
depends_on = None

SOURCES = {
    "0000_massive_sumo": "aa06022a728cbd9a92dd221357f57e5f2baaf8385054f273744b0dd6eea7f5e1",
    "0001_runtime_security": "826ab2dc604f73b3f85eba9e0f2034f11198b8c5e97d16295ee321926d4e24e2",
    "0002_personal_cart": "b10bab268c454afc5f18c8d91e4d2295fab10f1e4d5865838afe281e71cbdb83",
    "0003_cart_access": "31fc487a9267a0a6588a50ab030e41b691f3ccba65cc345cea1985360b376845",
    "0004_checkout": "d44b22d72424f66a70699087e7e39cd27892f85442f7e2e23d717512dc15c3dc",
    "0005_order_access": "0a2f664ce36b5bf5d7b7da84a56162dfa5293145ded4008e0c7534fd693972c4",
}


def upgrade() -> None:
    directory = Path(__file__).resolve().parents[2] / "packages/db/drizzle"
    scripts: list[str] = []
    for name, expected in SOURCES.items():
        data = (directory / f"{name}.sql").read_bytes()
        if sha256(data).hexdigest() != expected:
            raise RuntimeError(f"Source migration changed: {name}")
        scripts.append(data.decode())
    db = op.get_bind()
    existing = db.scalar(text("select to_regnamespace('twiggy') is not null"))
    journal = db.scalar(text("select to_regclass('drizzle.__drizzle_migrations') is not null"))
    if existing or journal:
        if not existing or not journal:
            raise RuntimeError("Refusing incomplete Phase 4 installation")
        hashes = db.scalars(
            text("select hash from drizzle.__drizzle_migrations order by created_at")
        ).all()
        if hashes != list(SOURCES.values()):
            raise RuntimeError("Unexpected Drizzle migration history")
    else:
        for script in scripts:
            for statement in script.split("--> statement-breakpoint"):
                if statement.strip():
                    db.exec_driver_sql(statement)
    valid = db.scalar(
        text("""
       select count(*)=14 and count(*) filter (where relrowsecurity)=11
        and (select count(*) from pg_policies where schemaname='twiggy')=13
        and to_regprocedure('twiggy.advance_orders()') is not null
        and to_regprocedure('twiggy.touch_order(uuid,boolean)') is not null
        and to_regprocedure('twiggy.lock_checkout_items()') is not null
        from pg_class where relnamespace='twiggy'::regnamespace and relkind='r'
    """)
    )
    if not valid:
        raise RuntimeError("Refusing incomplete Phase 4 security and order schema")


def downgrade() -> None:
    raise RuntimeError(
        "The baseline preserves the existing database. Restore a verified backup instead."
    )
