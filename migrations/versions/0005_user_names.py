"""Store optional user first and last names for group order display labels."""

from alembic import op

revision = "user_names"
down_revision = "optional_budget"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    ALTER TABLE twiggy.users
        ADD COLUMN first_name text,
        ADD COLUMN last_name text,
        ADD CONSTRAINT user_first_name CHECK (
            first_name IS NULL OR char_length(btrim(first_name)) BETWEEN 1 AND 80
        ),
        ADD CONSTRAINT user_last_name CHECK (
            last_name IS NULL OR char_length(btrim(last_name)) BETWEEN 1 AND 80
        );
    GRANT UPDATE (first_name, last_name) ON twiggy.users TO twiggy_runtime;
    """)


def downgrade() -> None:
    raise RuntimeError("Restore a verified backup to retain user display names.")
