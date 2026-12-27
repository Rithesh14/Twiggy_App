"""Hold catalogue rows stable while validating personal and shared baskets."""

from alembic import op

revision = "checkout_locks"
down_revision = "user_names"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # FOR SHARE requires update privileges. Only the function owner has those.
    op.execute("""
    CREATE FUNCTION twiggy.lock_kitchen(target text) RETURNS void
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
    BEGIN
        IF nullif(current_setting('twiggy.actor_id',true),'') IS NULL THEN
            RAISE EXCEPTION 'Missing actor';
        END IF;
        PERFORM id FROM twiggy.restaurants WHERE id=target FOR SHARE;
        PERFORM id FROM twiggy.dishes WHERE restaurant_id=target ORDER BY id FOR SHARE;
    END $$;
    REVOKE ALL ON FUNCTION twiggy.lock_kitchen(text) FROM PUBLIC;
    GRANT EXECUTE ON FUNCTION twiggy.lock_kitchen(text) TO twiggy_runtime;
    """)


def downgrade() -> None:
    op.execute("DROP FUNCTION twiggy.lock_kitchen(text)")
