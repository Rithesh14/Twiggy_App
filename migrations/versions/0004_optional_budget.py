"""Allow web profiles and populated personal carts without a default budget cap."""

from alembic import op

revision = "optional_budget"
down_revision = "extras"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    ALTER TABLE twiggy.profiles
        ALTER COLUMN budget_paise DROP NOT NULL,
        DROP CONSTRAINT profile_budget,
        ADD CONSTRAINT profile_budget CHECK (budget_paise IS NULL OR budget_paise >= 0);
    ALTER TABLE twiggy.carts
        DROP CONSTRAINT cart_limits,
        ADD CONSTRAINT cart_limits CHECK (
            (diet IS NOT NULL OR cap_paise IS NULL)
            AND (cap_paise IS NULL OR cap_paise >= -1)
            AND eta_limit > 0
            AND array_position(excluded, NULL) IS NULL
        );
    """)


def downgrade() -> None:
    raise RuntimeError("Restore a verified backup to retain nullable budget profiles.")
