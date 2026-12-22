-- Custom SQL migration file, put your code below! --
DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'twiggy_runtime') THEN
    CREATE ROLE twiggy_runtime NOLOGIN;
  END IF;
END $$;
--> statement-breakpoint
REVOKE ALL ON SCHEMA twiggy FROM PUBLIC;
GRANT USAGE ON SCHEMA twiggy TO twiggy_runtime;
GRANT SELECT ON twiggy.restaurants, twiggy.dishes TO twiggy_runtime;
GRANT SELECT, INSERT ON twiggy.users, twiggy.carts, twiggy.credentials TO twiggy_runtime;
GRANT SELECT, INSERT, UPDATE ON twiggy.profiles TO twiggy_runtime;
GRANT UPDATE (revoked_at) ON twiggy.credentials TO twiggy_runtime;
--> statement-breakpoint
ALTER TABLE twiggy.users ENABLE ROW LEVEL SECURITY;
ALTER TABLE twiggy.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE twiggy.carts ENABLE ROW LEVEL SECURITY;
ALTER TABLE twiggy.credentials ENABLE ROW LEVEL SECURITY;
--> statement-breakpoint
CREATE POLICY own_user ON twiggy.users TO twiggy_runtime
  USING (id = nullif(current_setting('twiggy.actor_id', true), '')::uuid);
CREATE POLICY own_profile ON twiggy.profiles TO twiggy_runtime
  USING (user_id = nullif(current_setting('twiggy.actor_id', true), '')::uuid);
CREATE POLICY own_cart ON twiggy.carts TO twiggy_runtime
  USING (user_id = nullif(current_setting('twiggy.actor_id', true), '')::uuid);
CREATE POLICY credential_lookup ON twiggy.credentials FOR SELECT TO twiggy_runtime
  USING (digest = nullif(current_setting('twiggy.credential_digest', true), ''));
CREATE POLICY credential_revocation ON twiggy.credentials FOR UPDATE TO twiggy_runtime
  USING (digest = nullif(current_setting('twiggy.credential_digest', true), ''))
  WITH CHECK (digest = nullif(current_setting('twiggy.credential_digest', true), ''));
CREATE POLICY credential_issue ON twiggy.credentials FOR INSERT TO twiggy_runtime
  WITH CHECK (user_id = nullif(current_setting('twiggy.actor_id', true), '')
    ::uuid AND EXISTS (
      SELECT 1 FROM twiggy.users
      WHERE id = user_id AND ((kind = 'web' AND scope = 'session')
        OR (kind = 'evaluation' AND scope = 'mcp'))
    ));
