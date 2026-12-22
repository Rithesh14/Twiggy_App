CREATE SCHEMA "twiggy";--> statement-breakpoint
CREATE TYPE "twiggy"."allergen" AS ENUM('dairy', 'egg', 'gluten', 'peanut', 'shellfish', 'soy', 'tree_nut');--> statement-breakpoint
CREATE TYPE "twiggy"."city" AS ENUM('Bengaluru', 'Chennai', 'Delhi', 'Hyderabad', 'Mumbai', 'Pune');--> statement-breakpoint
CREATE TYPE "twiggy"."credential_scope" AS ENUM('session', 'mcp');--> statement-breakpoint
CREATE TYPE "twiggy"."diet" AS ENUM('veg', 'jain', 'eggetarian', 'nonveg');--> statement-breakpoint
CREATE TYPE "twiggy"."food" AS ENUM('veg', 'egg', 'nonveg');--> statement-breakpoint
CREATE TYPE "twiggy"."identity_kind" AS ENUM('web', 'evaluation');--> statement-breakpoint
CREATE TYPE "twiggy"."location_source" AS ENUM('address', 'city_median');--> statement-breakpoint
CREATE TABLE "twiggy"."carts" (
	"user_id" uuid PRIMARY KEY NOT NULL,
	"revision" integer DEFAULT 0 NOT NULL,
	"created_at" timestamp with time zone DEFAULT now() NOT NULL,
	CONSTRAINT "cart_revision" CHECK ("twiggy"."carts"."revision" >= 0)
);
--> statement-breakpoint
CREATE TABLE "twiggy"."credentials" (
	"digest" text PRIMARY KEY NOT NULL,
	"user_id" uuid NOT NULL,
	"scope" "twiggy"."credential_scope" NOT NULL,
	"created_at" timestamp with time zone DEFAULT now() NOT NULL,
	"expires_at" timestamp with time zone NOT NULL,
	"revoked_at" timestamp with time zone,
	CONSTRAINT "credential_digest" CHECK ("twiggy"."credentials"."digest" ~ '^[a-f0-9]{64}$'),
	CONSTRAINT "credential_expiry" CHECK ("twiggy"."credentials"."expires_at" > "twiggy"."credentials"."created_at")
);
--> statement-breakpoint
CREATE TABLE "twiggy"."restaurant_descriptions" (
	"restaurant_id" text PRIMARY KEY NOT NULL,
	"raw" text NOT NULL
);
--> statement-breakpoint
CREATE TABLE "twiggy"."dishes" (
	"id" text PRIMARY KEY NOT NULL,
	"restaurant_id" text NOT NULL,
	"name" text NOT NULL,
	"veg_type" "twiggy"."food" NOT NULL,
	"jain_friendly" boolean NOT NULL,
	"spice_level" integer NOT NULL,
	"allergens" "twiggy"."allergen"[] NOT NULL,
	"price_paise" integer NOT NULL,
	"prep_minutes" integer NOT NULL,
	"rating" double precision NOT NULL,
	CONSTRAINT "dish_id" CHECK ("twiggy"."dishes"."id" ~ '^D[0-9]{4}$'),
	CONSTRAINT "dish_values" CHECK ("twiggy"."dishes"."rating" BETWEEN 0 AND 5 AND "twiggy"."dishes"."spice_level" BETWEEN 0 AND 5
    AND "twiggy"."dishes"."price_paise" > 0 AND "twiggy"."dishes"."prep_minutes" > 0),
	CONSTRAINT "dish_food_flags" CHECK ((NOT "twiggy"."dishes"."jain_friendly" OR "twiggy"."dishes"."veg_type" = 'veg')
    AND ("twiggy"."dishes"."veg_type" <> 'egg' OR 'egg' = ANY("twiggy"."dishes"."allergens"))
    AND ("twiggy"."dishes"."veg_type" <> 'veg' OR NOT ('egg' = ANY("twiggy"."dishes"."allergens")))
    AND cardinality("twiggy"."dishes"."allergens") <= 7 AND array_position("twiggy"."dishes"."allergens", NULL) IS NULL)
);
--> statement-breakpoint
CREATE TABLE "twiggy"."profiles" (
	"user_id" uuid PRIMARY KEY NOT NULL,
	"city" "twiggy"."city" NOT NULL,
	"diet" "twiggy"."diet" NOT NULL,
	"allergens" "twiggy"."allergen"[] NOT NULL,
	"budget_paise" integer NOT NULL,
	"address" text,
	"latitude" double precision NOT NULL,
	"longitude" double precision NOT NULL,
	"location_source" "twiggy"."location_source" NOT NULL,
	"updated_at" timestamp with time zone DEFAULT now() NOT NULL,
	CONSTRAINT "profile_budget" CHECK ("twiggy"."profiles"."budget_paise" >= 0),
	CONSTRAINT "profile_coordinates" CHECK ("twiggy"."profiles"."latitude" BETWEEN -90 AND 90 AND "twiggy"."profiles"."longitude" BETWEEN -180 AND 180),
	CONSTRAINT "profile_location" CHECK (("twiggy"."profiles"."location_source" = 'city_median' AND "twiggy"."profiles"."address" IS NULL)
    OR ("twiggy"."profiles"."location_source" = 'address' AND "twiggy"."profiles"."address" IS NOT NULL AND char_length(btrim("twiggy"."profiles"."address")) BETWEEN 1 AND 400)),
	CONSTRAINT "profile_allergens" CHECK (cardinality("twiggy"."profiles"."allergens") <= 7 AND array_position("twiggy"."profiles"."allergens", NULL) IS NULL)
);
--> statement-breakpoint
CREATE TABLE "twiggy"."restaurants" (
	"id" text PRIMARY KEY NOT NULL,
	"name" text NOT NULL,
	"city" "twiggy"."city" NOT NULL,
	"cuisine" text NOT NULL,
	"latitude" double precision NOT NULL,
	"longitude" double precision NOT NULL,
	"rating" double precision NOT NULL,
	"open_hours" text NOT NULL,
	"is_open" boolean NOT NULL,
	"price_band" integer NOT NULL,
	CONSTRAINT "restaurant_id" CHECK ("twiggy"."restaurants"."id" ~ '^R[0-9]{3}$'),
	CONSTRAINT "restaurant_coordinates" CHECK ("twiggy"."restaurants"."latitude" BETWEEN -90 AND 90 AND "twiggy"."restaurants"."longitude" BETWEEN -180 AND 180),
	CONSTRAINT "restaurant_rating" CHECK ("twiggy"."restaurants"."rating" BETWEEN 0 AND 5),
	CONSTRAINT "restaurant_price_band" CHECK ("twiggy"."restaurants"."price_band" BETWEEN 1 AND 4),
	CONSTRAINT "restaurant_hours" CHECK ("twiggy"."restaurants"."open_hours" ~ '^([01][0-9]|2[0-3]):[0-5][0-9]-([01][0-9]|2[0-3]):[0-5][0-9]$')
);
--> statement-breakpoint
CREATE TABLE "twiggy"."users" (
	"id" uuid PRIMARY KEY NOT NULL,
	"kind" "twiggy"."identity_kind" NOT NULL,
	"created_at" timestamp with time zone DEFAULT now() NOT NULL
);
--> statement-breakpoint
ALTER TABLE "twiggy"."carts" ADD CONSTRAINT "carts_user_id_users_id_fk" FOREIGN KEY ("user_id") REFERENCES "twiggy"."users"("id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
ALTER TABLE "twiggy"."credentials" ADD CONSTRAINT "credentials_user_id_users_id_fk" FOREIGN KEY ("user_id") REFERENCES "twiggy"."users"("id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
ALTER TABLE "twiggy"."restaurant_descriptions" ADD CONSTRAINT "restaurant_descriptions_restaurant_id_restaurants_id_fk" FOREIGN KEY ("restaurant_id") REFERENCES "twiggy"."restaurants"("id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
ALTER TABLE "twiggy"."dishes" ADD CONSTRAINT "dishes_restaurant_id_restaurants_id_fk" FOREIGN KEY ("restaurant_id") REFERENCES "twiggy"."restaurants"("id") ON DELETE no action ON UPDATE no action;--> statement-breakpoint
ALTER TABLE "twiggy"."profiles" ADD CONSTRAINT "profiles_user_id_users_id_fk" FOREIGN KEY ("user_id") REFERENCES "twiggy"."users"("id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
CREATE INDEX "credentials_user_id_idx" ON "twiggy"."credentials" USING btree ("user_id");--> statement-breakpoint
CREATE INDEX "dishes_restaurant_id_idx" ON "twiggy"."dishes" USING btree ("restaurant_id");--> statement-breakpoint
CREATE INDEX "restaurants_city_idx" ON "twiggy"."restaurants" USING btree ("city");
