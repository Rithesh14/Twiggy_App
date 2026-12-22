GRANT UPDATE (revision, diet, excluded, cap_paise, eta_limit) ON twiggy.carts TO twiggy_runtime;
GRANT SELECT, INSERT, DELETE ON twiggy.cart_lines TO twiggy_runtime;
GRANT SELECT, INSERT ON twiggy.cart_receipts TO twiggy_runtime;
--> statement-breakpoint
ALTER TABLE twiggy.cart_lines ENABLE ROW LEVEL SECURITY;
ALTER TABLE twiggy.cart_receipts ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_lines ON twiggy.cart_lines TO twiggy_runtime
  USING (user_id = nullif(current_setting('twiggy.actor_id', true), '')::uuid);
CREATE POLICY own_receipts ON twiggy.cart_receipts TO twiggy_runtime
  USING (user_id = nullif(current_setting('twiggy.actor_id', true), '')::uuid);
