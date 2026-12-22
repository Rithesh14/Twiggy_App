"""Opt-in history and separately versioned group baskets."""

from alembic import op

revision = "extras"
down_revision = "genie"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE twiggy.memory_settings(
        user_id uuid PRIMARY KEY REFERENCES twiggy.users ON DELETE CASCADE,
        enabled boolean NOT NULL, cleared_at timestamptz
    );
    ALTER TABLE twiggy.memory_settings ENABLE ROW LEVEL SECURITY;
    CREATE POLICY personal_memory ON twiggy.memory_settings TO twiggy_runtime
    USING (user_id=nullif(current_setting('twiggy.actor_id',true),'')::uuid);
    CREATE TABLE twiggy.shared_carts(
        cart_id uuid PRIMARY KEY,
        user_id uuid NOT NULL REFERENCES twiggy.users ON DELETE CASCADE,
        restaurant_id text NOT NULL REFERENCES twiggy.restaurants,
        revision integer NOT NULL CHECK(revision>=0),
        members jsonb NOT NULL, rules jsonb NOT NULL,
        invite_hash text UNIQUE, expires_at timestamptz NOT NULL,
        order_id uuid, closed boolean NOT NULL
    );
    ALTER TABLE twiggy.shared_carts ENABLE ROW LEVEL SECURITY;
    CREATE POLICY group_participants ON twiggy.shared_carts TO twiggy_runtime
    USING (members ? nullif(current_setting('twiggy.actor_id',true),'')
        OR (invite_hash=nullif(current_setting('twiggy.invite',true),'') AND expires_at>clock_timestamp()))
    WITH CHECK (members ? nullif(current_setting('twiggy.actor_id',true),''));
    GRANT SELECT,INSERT,UPDATE ON twiggy.memory_settings,twiggy.shared_carts TO twiggy_runtime;
    """)


def downgrade() -> None:
    raise RuntimeError("Restore a verified backup to retain group and consent records.")
