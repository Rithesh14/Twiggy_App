from hashlib import sha256
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from conftest import OWNER, RUNTIME
from psycopg import sql
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine

from apps.api.contracts import Evaluation
from apps.api.db.connection import runtime_engine, verify_runtime
from apps.api.db.identity import IdentityStore
from apps.api.db.schema import metadata

pytestmark = pytest.mark.integration


def test_python_stack_initialized(owner: Engine):
    with owner.connect() as db:
        assert db.scalar(text("select version_num from twiggy_alembic_version")) == "checkout_locks"
        assert db.scalar(text("select count(*) from twiggy.restaurants")) == 120
        assert db.scalar(text("select count(distinct city) from twiggy.restaurants")) == 6


def test_runtime_permissions_and_empty_context(owner: Engine):
    with pytest.raises(RuntimeError, match="restricted"):
        verify_runtime(owner)
    engine = runtime_engine(RUNTIME)
    try:
        verify_runtime(engine)
        with engine.connect() as conn:
            for table in (
                "users",
                "carts",
                "profiles",
                "credentials",
                "quotes",
                "orders",
                "genie_threads",
                "genie_turns",
                "genie_events",
                "memory_settings",
                "shared_carts",
            ):
                assert conn.execute(text(f"select count(*) from twiggy.{table}")).scalar_one() == 0
    finally:
        engine.dispose()


def test_repeated_upgrade_does_not_recreate_tables(owner: Engine, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("MIGRATION_DATABASE_URL", OWNER)
    config = Config("alembic.ini")

    def state():
        with owner.connect() as conn:
            return conn.execute(
                text("select 'twiggy.users'::regclass::oid, count(*) from twiggy.users")
            ).one()

    before = state()
    command.upgrade(config, "head")
    command.upgrade(config, "head")
    command.check(config)
    assert state() == before
    assert len(metadata.tables) == 19
    assert set(t.name for t in metadata.tables.values()) == set(
        inspect(owner).get_table_names(schema="twiggy")
    )


def test_new_database_and_partial_install(monkeypatch: pytest.MonkeyPatch):
    dbname = "fresh_" + uuid4().hex
    admin = OWNER.replace("postgresql+psycopg", "postgresql")
    url = OWNER.rsplit("/", 1)[0] + "/" + dbname
    monkeypatch.setenv("MIGRATION_DATABASE_URL", url)
    config = Config("alembic.ini")
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(sql.SQL("create database {}").format(sql.Identifier(dbname)))
        engine = create_engine(url)
        try:
            with engine.begin() as db:
                db.execute(text("create schema twiggy"))
            with pytest.raises(RuntimeError, match="incomplete"):
                command.upgrade(config, "head")
            with engine.begin() as db:
                db.execute(text("drop schema twiggy"))
            command.upgrade(config, "phase4")
            empty = Evaluation.model_validate(
                {"city": "Pune", "diet": "veg", "allergens": [], "budget": 500}
            )
            runtime = runtime_engine(RUNTIME.rsplit("/", 1)[0] + "/" + dbname)
            try:
                verify_runtime(runtime)
                assert IdentityStore(runtime).mint_evaluation(empty) is None
            finally:
                runtime.dispose()
            with engine.connect() as db:
                assert db.scalar(text("select count(*) from twiggy.users")) == 0
                assert len(inspect(db).get_table_names(schema="twiggy")) == 14
                assert (
                    db.execute(
                        text("select count(*) from pg_policies where schemaname='twiggy'")
                    ).scalar_one()
                    >= 13
                )
                assert db.execute(
                    text("select to_regprocedure('twiggy.advance_orders()') is not null")
                ).scalar_one()
            # Only this throwaway database is converted into a legacy adoption fixture.
            hashes = [
                sha256(f.read_bytes()).hexdigest()
                for f in sorted(Path("packages/db/drizzle").glob("*.sql"))
            ]
            assert len(hashes) == 6
            with engine.begin() as db:
                original = db.scalar(text("select 'twiggy.users'::regclass::oid"))
                db.execute(text("drop table twiggy_alembic_version"))
                db.execute(text("create schema drizzle"))
                db.execute(
                    text("create table drizzle.__drizzle_migrations (hash text, created_at bigint)")
                )
                db.execute(
                    text("insert into drizzle.__drizzle_migrations values (:hash, :seq)"),
                    [{"hash": h, "seq": i} for i, h in enumerate(hashes[:-1])],
                )
            with pytest.raises(RuntimeError, match="Unexpected Drizzle"):
                command.upgrade(config, "head")
            with engine.begin() as db:
                db.execute(
                    text("insert into drizzle.__drizzle_migrations values (:hash, 5)"),
                    {"hash": hashes[-1]},
                )
            command.upgrade(config, "head")
            command.check(config)
            with engine.connect() as db:
                assert db.scalar(text("select 'twiggy.users'::regclass::oid")) == original
                assert (
                    db.scalar(text("select version_num from twiggy_alembic_version"))
                    == "checkout_locks"
                )
        finally:
            engine.dispose()
            conn.execute(sql.SQL("drop database {}").format(sql.Identifier(dbname)))
