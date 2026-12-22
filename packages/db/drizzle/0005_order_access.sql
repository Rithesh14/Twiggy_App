GRANT SELECT, INSERT, UPDATE, DELETE ON twiggy.quotes TO twiggy_runtime;
GRANT SELECT, INSERT ON twiggy.orders, twiggy.order_items, twiggy.order_events,
  twiggy.placement_attempts TO twiggy_runtime;
ALTER TABLE twiggy.quotes ENABLE ROW LEVEL SECURITY;
ALTER TABLE twiggy.orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE twiggy.order_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE twiggy.order_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE twiggy.placement_attempts ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_quotes ON twiggy.quotes TO twiggy_runtime
  USING (user_id = nullif(current_setting('twiggy.actor_id', true),'')::uuid);
CREATE POLICY own_orders ON twiggy.orders TO twiggy_runtime
  USING (user_id = nullif(current_setting('twiggy.actor_id', true),'')::uuid)
  WITH CHECK (user_id = nullif(current_setting('twiggy.actor_id', true),'')::uuid AND status = 'PLACED');
CREATE POLICY own_items ON twiggy.order_items TO twiggy_runtime
  USING (user_id = nullif(current_setting('twiggy.actor_id', true),'')::uuid);
CREATE POLICY own_events ON twiggy.order_events TO twiggy_runtime
  USING (user_id = nullif(current_setting('twiggy.actor_id', true),'')::uuid)
  WITH CHECK (user_id = nullif(current_setting('twiggy.actor_id', true),'')::uuid
    AND seq = 1 AND status = 'PLACED');
CREATE POLICY own_attempts ON twiggy.placement_attempts TO twiggy_runtime
  USING (user_id = nullif(current_setting('twiggy.actor_id', true),'')::uuid);
--> statement-breakpoint
-- Lock the selected rows without granting catalogue UPDATE to the runtime.
CREATE FUNCTION twiggy.lock_checkout_items() RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
BEGIN
  PERFORM d.id FROM twiggy.cart_lines l JOIN twiggy.dishes d ON d.id=l.dish_id
    JOIN twiggy.restaurants r ON r.id=d.restaurant_id
    WHERE l.user_id=nullif(current_setting('twiggy.actor_id',true),'')::uuid
    ORDER BY r.id, d.id FOR SHARE OF l, d, r;
END $$;
REVOKE ALL ON FUNCTION twiggy.lock_checkout_items() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION twiggy.lock_checkout_items() TO twiggy_runtime;
--> statement-breakpoint
-- Only the wrappers below can invoke this transition routine. Both hold the order lock.
CREATE FUNCTION twiggy.progress_locked(o twiggy.orders, cancel_requested boolean) RETURNS void
LANGUAGE plpgsql SET search_path = pg_catalog AS $$
DECLARE
  observed timestamptz := clock_timestamp();
  changed boolean := false;
  event_no integer;
BEGIN
  WHILE o.next_due_at IS NOT NULL AND o.next_due_at <= observed LOOP
    o.updated_at := o.next_due_at;
    CASE o.status
      WHEN 'PLACED' THEN o.status := 'ACCEPTED'; event_no := 2; o.next_due_at := o.placed_at + interval '45 seconds';
      WHEN 'ACCEPTED' THEN o.status := 'PREPARING'; event_no := 3; o.next_due_at := o.placed_at + interval '90 seconds';
      WHEN 'PREPARING' THEN o.status := 'OUT_FOR_DELIVERY'; event_no := 4; o.next_due_at := o.placed_at + interval '150 seconds';
      WHEN 'OUT_FOR_DELIVERY' THEN o.status := 'DELIVERED'; event_no := 5; o.next_due_at := NULL;
      ELSE RAISE EXCEPTION 'Invalid pending order';
    END CASE;
    INSERT INTO twiggy.order_events(user_id,order_id,seq,status,at)
      VALUES(o.user_id,o.id,event_no,o.status,o.updated_at);
    changed := true;
  END LOOP;
  IF cancel_requested AND o.status IN ('PLACED','ACCEPTED') THEN
    event_no := CASE WHEN o.status='PLACED' THEN 2 ELSE 3 END;
    o.status := 'CANCELLED';
    o.updated_at := observed;
    o.next_due_at := NULL;
    INSERT INTO twiggy.order_events(user_id,order_id,seq,status,at)
      VALUES(o.user_id,o.id,event_no,o.status,o.updated_at);
    changed := true;
  END IF;
  IF changed THEN
    UPDATE twiggy.orders SET status=o.status,updated_at=o.updated_at,next_due_at=o.next_due_at
      WHERE id=o.id;
  END IF;
END $$;
REVOKE ALL ON FUNCTION twiggy.progress_locked(twiggy.orders,boolean) FROM PUBLIC;
--> statement-breakpoint
CREATE FUNCTION twiggy.touch_order(target uuid, cancel_requested boolean) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
DECLARE o twiggy.orders;
BEGIN
  SELECT * INTO o FROM twiggy.orders WHERE id=target
    AND user_id=nullif(current_setting('twiggy.actor_id',true),'')::uuid FOR UPDATE;
  IF FOUND THEN PERFORM twiggy.progress_locked(o,cancel_requested); END IF;
END $$;
REVOKE ALL ON FUNCTION twiggy.touch_order(uuid,boolean) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION twiggy.touch_order(uuid,boolean) TO twiggy_runtime;
--> statement-breakpoint
-- This job can only process due transitions. It accepts no caller clock or actor
-- and returns no data across the row-security boundary.
CREATE FUNCTION twiggy.advance_orders() RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
DECLARE o twiggy.orders;
BEGIN
  FOR o IN SELECT * FROM twiggy.orders WHERE next_due_at<=statement_timestamp()
    ORDER BY next_due_at,id LIMIT 100 FOR UPDATE SKIP LOCKED
  LOOP
    PERFORM twiggy.progress_locked(o,false);
  END LOOP;
END $$;
REVOKE ALL ON FUNCTION twiggy.advance_orders() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION twiggy.advance_orders() TO twiggy_runtime;
