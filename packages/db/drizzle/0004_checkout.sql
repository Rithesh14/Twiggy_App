CREATE TYPE "twiggy"."order_state" AS ENUM('PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED', 'CANCELLED');--> statement-breakpoint
CREATE TABLE "twiggy"."order_events" (
	"user_id" uuid NOT NULL,
	"order_id" uuid NOT NULL,
	"seq" integer NOT NULL,
	"status" "twiggy"."order_state" NOT NULL,
	"at" timestamp (3) with time zone NOT NULL,
	CONSTRAINT "order_events_order_id_seq_pk" PRIMARY KEY("order_id","seq"),
	CONSTRAINT "order_events_order_id_status_unique" UNIQUE("order_id","status"),
	CONSTRAINT "order_sequence" CHECK ("twiggy"."order_events"."seq" between 1 and 5)
);
--> statement-breakpoint
CREATE TABLE "twiggy"."order_items" (
	"user_id" uuid NOT NULL,
	"order_id" uuid NOT NULL,
	"dish_id" text NOT NULL,
	"name" text NOT NULL,
	"quantity" integer NOT NULL,
	"unit_paise" integer NOT NULL,
	CONSTRAINT "order_items_order_id_dish_id_pk" PRIMARY KEY("order_id","dish_id"),
	CONSTRAINT "order_line" CHECK ("twiggy"."order_items"."quantity" between 1 and 99 and "twiggy"."order_items"."unit_paise">0)
);
--> statement-breakpoint
CREATE TABLE "twiggy"."orders" (
	"id" uuid PRIMARY KEY DEFAULT gen_random_uuid() NOT NULL,
	"user_id" uuid NOT NULL,
	"family" uuid NOT NULL,
	"cart_id" uuid NOT NULL,
	"revision" integer NOT NULL,
	"restaurant_id" text NOT NULL,
	"total_paise" integer NOT NULL,
	"fees_paise" integer NOT NULL,
	"eta_minutes" integer NOT NULL,
	"destination" jsonb NOT NULL,
	"constraints" jsonb NOT NULL,
	"status" "twiggy"."order_state" NOT NULL,
	"placed_at" timestamp (3) with time zone NOT NULL,
	"updated_at" timestamp (3) with time zone NOT NULL,
	"next_due_at" timestamp (3) with time zone,
	CONSTRAINT "orders_family_unique" UNIQUE("family"),
	CONSTRAINT "orders_cart_id_revision_unique" UNIQUE("cart_id","revision"),
	CONSTRAINT "orders_user_id_id_unique" UNIQUE("user_id","id"),
	CONSTRAINT "order_amounts" CHECK ("twiggy"."orders"."total_paise">="twiggy"."orders"."fees_paise" and "twiggy"."orders"."fees_paise">=0 and "twiggy"."orders"."eta_minutes">=0 and "twiggy"."orders"."revision">=0),
	CONSTRAINT "order_job" CHECK (("twiggy"."orders"."status" in ('CANCELLED','DELIVERED')) = ("twiggy"."orders"."next_due_at" is null))
);
--> statement-breakpoint
CREATE TABLE "twiggy"."placement_attempts" (
	"user_id" uuid NOT NULL,
	"digest" text NOT NULL,
	"request_key" text,
	"order_id" uuid,
	"created_at" timestamp with time zone DEFAULT now() NOT NULL,
	CONSTRAINT "placement_attempts_user_id_digest_pk" PRIMARY KEY("user_id","digest"),
	CONSTRAINT "placement_attempts_user_id_request_key_unique" UNIQUE("user_id","request_key"),
	CONSTRAINT "attempt_digest" CHECK ("twiggy"."placement_attempts"."digest" ~ '^[a-f0-9]{64}$' and "twiggy"."placement_attempts"."request_key" ~ '^[a-f0-9]{64}$')
);
--> statement-breakpoint
CREATE TABLE "twiggy"."quotes" (
	"user_id" uuid PRIMARY KEY NOT NULL,
	"family" uuid NOT NULL,
	"digest" text NOT NULL,
	"revision" integer NOT NULL,
	"stage" integer NOT NULL,
	"expires_at" timestamp (3) with time zone NOT NULL,
	"constraints" jsonb NOT NULL,
	"snapshot" jsonb NOT NULL,
	"fingerprint" text NOT NULL,
	CONSTRAINT "quotes_family_unique" UNIQUE("family"),
	CONSTRAINT "quotes_digest_unique" UNIQUE("digest"),
	CONSTRAINT "quote_valid" CHECK ("twiggy"."quotes"."stage" in (1,2) and "twiggy"."quotes"."revision">=0 and "twiggy"."quotes"."digest" ~ '^[a-f0-9]{64}$' and "twiggy"."quotes"."fingerprint" ~ '^[a-f0-9]{64}$')
);
--> statement-breakpoint
ALTER TABLE "twiggy"."order_events" ADD CONSTRAINT "order_events_user_id_order_id_orders_user_id_id_fk" FOREIGN KEY ("user_id","order_id") REFERENCES "twiggy"."orders"("user_id","id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
ALTER TABLE "twiggy"."order_items" ADD CONSTRAINT "order_items_user_id_order_id_orders_user_id_id_fk" FOREIGN KEY ("user_id","order_id") REFERENCES "twiggy"."orders"("user_id","id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
ALTER TABLE "twiggy"."orders" ADD CONSTRAINT "orders_user_id_users_id_fk" FOREIGN KEY ("user_id") REFERENCES "twiggy"."users"("id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
ALTER TABLE "twiggy"."placement_attempts" ADD CONSTRAINT "placement_attempts_user_id_users_id_fk" FOREIGN KEY ("user_id") REFERENCES "twiggy"."users"("id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
ALTER TABLE "twiggy"."placement_attempts" ADD CONSTRAINT "placement_attempts_user_id_order_id_orders_user_id_id_fk" FOREIGN KEY ("user_id","order_id") REFERENCES "twiggy"."orders"("user_id","id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
ALTER TABLE "twiggy"."quotes" ADD CONSTRAINT "quotes_user_id_users_id_fk" FOREIGN KEY ("user_id") REFERENCES "twiggy"."users"("id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
CREATE INDEX "orders_due_idx" ON "twiggy"."orders" USING btree ("next_due_at") WHERE "twiggy"."orders"."next_due_at" is not null;