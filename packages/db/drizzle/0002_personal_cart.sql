CREATE TABLE "twiggy"."cart_lines" (
	"user_id" uuid NOT NULL,
	"dish_id" text NOT NULL,
	"quantity" integer NOT NULL,
	"unit_paise" integer NOT NULL,
	"min_spice" integer NOT NULL,
	"max_spice" integer NOT NULL,
	CONSTRAINT "cart_lines_user_id_dish_id_pk" PRIMARY KEY("user_id","dish_id"),
	CONSTRAINT "cart_line_values" CHECK ("twiggy"."cart_lines"."quantity" BETWEEN 1 AND 99 AND "twiggy"."cart_lines"."unit_paise" > 0 AND "twiggy"."cart_lines"."min_spice" BETWEEN 0 AND "twiggy"."cart_lines"."max_spice" AND "twiggy"."cart_lines"."max_spice" <= 5)
);
--> statement-breakpoint
CREATE TABLE "twiggy"."cart_receipts" (
	"user_id" uuid NOT NULL,
	"request_id" text NOT NULL,
	"fingerprint" text NOT NULL,
	"result" jsonb NOT NULL,
	"created_at" timestamp with time zone DEFAULT now() NOT NULL,
	CONSTRAINT "cart_receipts_user_id_request_id_pk" PRIMARY KEY("user_id","request_id"),
	CONSTRAINT "receipt_values" CHECK (length("twiggy"."cart_receipts"."request_id") BETWEEN 1 AND 128 AND "twiggy"."cart_receipts"."fingerprint" ~ '^[a-f0-9]{64}$')
);
--> statement-breakpoint
ALTER TABLE "twiggy"."carts" ADD COLUMN "cart_id" uuid DEFAULT gen_random_uuid() NOT NULL;--> statement-breakpoint
ALTER TABLE "twiggy"."carts" ADD COLUMN "diet" "twiggy"."diet";--> statement-breakpoint
ALTER TABLE "twiggy"."carts" ADD COLUMN "excluded" "twiggy"."allergen"[] DEFAULT '{}' NOT NULL;--> statement-breakpoint
ALTER TABLE "twiggy"."carts" ADD COLUMN "cap_paise" integer;--> statement-breakpoint
ALTER TABLE "twiggy"."carts" ADD COLUMN "eta_limit" integer;--> statement-breakpoint
ALTER TABLE "twiggy"."cart_lines" ADD CONSTRAINT "cart_lines_user_id_carts_user_id_fk" FOREIGN KEY ("user_id") REFERENCES "twiggy"."carts"("user_id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
ALTER TABLE "twiggy"."cart_lines" ADD CONSTRAINT "cart_lines_dish_id_dishes_id_fk" FOREIGN KEY ("dish_id") REFERENCES "twiggy"."dishes"("id") ON DELETE no action ON UPDATE no action;--> statement-breakpoint
ALTER TABLE "twiggy"."cart_receipts" ADD CONSTRAINT "cart_receipts_user_id_carts_user_id_fk" FOREIGN KEY ("user_id") REFERENCES "twiggy"."carts"("user_id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
ALTER TABLE "twiggy"."carts" ADD CONSTRAINT "carts_cart_id_unique" UNIQUE("cart_id");--> statement-breakpoint
ALTER TABLE "twiggy"."carts" ADD CONSTRAINT "cart_limits" CHECK (("twiggy"."carts"."diet" IS NULL) = ("twiggy"."carts"."cap_paise" IS NULL) AND "twiggy"."carts"."cap_paise" >= -1 AND "twiggy"."carts"."eta_limit" > 0 AND array_position("twiggy"."carts"."excluded",NULL) IS NULL);