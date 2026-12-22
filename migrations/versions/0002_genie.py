"""Actor-scoped thread, duplicate-turn guard and committed change feed."""

from alembic import op

revision = "genie"
down_revision = "phase4"
branch_labels = depends_on = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE twiggy.genie_threads (
        user_id uuid PRIMARY KEY REFERENCES twiggy.users(id) ON DELETE CASCADE,
        revision integer NOT NULL, data jsonb NOT NULL, active uuid, lease_until timestamptz
    );
    CREATE TABLE twiggy.genie_turns (
        user_id uuid REFERENCES twiggy.users(id) ON DELETE CASCADE,
        turn_id uuid NOT NULL, PRIMARY KEY(user_id,turn_id)
    );
    CREATE TABLE twiggy.genie_events (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        user_id uuid NOT NULL REFERENCES twiggy.users(id) ON DELETE CASCADE,
        kind text NOT NULL, payload jsonb NOT NULL, turn_id uuid
    );
    CREATE INDEX genie_events_owner ON twiggy.genie_events(user_id,id);
    GRANT SELECT, INSERT, UPDATE ON twiggy.genie_threads TO twiggy_runtime;
    GRANT SELECT, INSERT ON twiggy.genie_turns TO twiggy_runtime;
    GRANT SELECT ON twiggy.genie_events TO twiggy_runtime;
    """)
    for table in ("genie_threads", "genie_turns", "genie_events"):
        op.execute(f"""ALTER TABLE twiggy.{table} ENABLE ROW LEVEL SECURITY;
            CREATE POLICY own_{table} ON twiggy.{table}
            USING (user_id = nullif(current_setting('twiggy.actor_id',true),'')::uuid);
        """)
    op.execute("""
    CREATE FUNCTION twiggy.publish_change() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
    DECLARE body jsonb;
    BEGIN
        IF NOT EXISTS (SELECT FROM twiggy.users WHERE id=NEW.user_id AND kind='web') THEN
            RETURN NEW;
        END IF;
        -- Serialize ID allocation for this audience through commit, including concurrent workers.
        PERFORM pg_advisory_xact_lock(hashtextextended(NEW.user_id::text, 5));
        IF TG_ARGV[0]='order' THEN
            body := jsonb_build_object('order_id',NEW.order_id,'status',NEW.status,'seq',NEW.seq);
        ELSE
            body := jsonb_build_object('version',NEW.revision);
        END IF;
        INSERT INTO twiggy.genie_events(user_id,kind,payload,turn_id)
        VALUES (NEW.user_id,TG_ARGV[0],body,nullif(current_setting('twiggy.turn_id',true),'')::uuid);
        RETURN NEW;
    END $$;
    REVOKE ALL ON FUNCTION twiggy.publish_change() FROM PUBLIC;
    CREATE TRIGGER cart_change AFTER UPDATE OF revision ON twiggy.carts
        FOR EACH ROW EXECUTE FUNCTION twiggy.publish_change('cart');
    CREATE TRIGGER thread_change AFTER UPDATE OF revision ON twiggy.genie_threads
        FOR EACH ROW EXECUTE FUNCTION twiggy.publish_change('thread');
    CREATE TRIGGER order_change AFTER INSERT ON twiggy.order_events
        FOR EACH ROW EXECUTE FUNCTION twiggy.publish_change('order');
    """)


def downgrade() -> None:
    raise RuntimeError("Restore a verified backup to retain turn receipts and events.")
