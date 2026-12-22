"""Online only. Never infer owner credentials from the runtime environment."""

import os

from alembic import context
from alembic.runtime.environment import NameFilterParentNames
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

from apps.api.db.connection import psycopg_url
from apps.api.db.schema import metadata


def include_name(name: str | None, kind: str, parents: NameFilterParentNames) -> bool:
    if kind == "schema":
        return name == "twiggy"
    return parents.get("schema_name") == "twiggy"


def run() -> None:
    if context.is_offline_mode():
        raise RuntimeError("The baseline requires live schema checks")
    engine = create_engine(
        psycopg_url(os.environ["MIGRATION_DATABASE_URL"]), poolclass=NullPool, hide_parameters=True
    )
    try:
        with engine.connect() as db:
            context.configure(
                connection=db,
                target_metadata=metadata,
                include_schemas=True,
                include_name=include_name,
                version_table="twiggy_alembic_version",
                compare_type=True,
                compare_server_default=True,
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


run()
