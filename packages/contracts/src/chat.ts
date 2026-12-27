import { z } from "zod";

const count = z.int().nonnegative();
const money = z.number().nonnegative();
const diet = z.enum(["veg", "eggetarian", "nonveg", "jain"]);
const id = z.string().regex(/^D[0-9]{4}$/);
const label = z.string().min(1).max(500);
export const itemSchema = z.object({
  dish_id: id,
  name: label,
  quantity: z.int().min(1).max(99),
  line_total: money,
});
const deliverySchema = z.object({
  is_open: z.boolean(),
  availability: label,
  prep_minutes: count.optional(),
  travel_minutes: count.optional(),
  distance_km: z.number().nonnegative().optional(),
  location_source: z.enum(["city_median", "address"]).optional(),
});
export const cartSchema = z.object({
  version: count,
  items: z.array(itemSchema),
  total: money,
  fees: money,
  eta_minutes: count.nullable(),
  can_preview: z.boolean(),
  blockers: z.array(label),
  effective_constraints: z.object({
    max_total: money.nullable().optional(),
    diet,
    exclude_allergens: z.array(label),
    max_eta_minutes: count.optional(),
  }),
});
export const orderSchema = z.object({
  order_id: z.uuid(),
  status: z.enum(["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"]),
  total: money,
});
export const optionSchema = z.object({
  dish_id: id,
  name: label,
  price: money,
  eta_minutes: count,
  prep_minutes: count.nullable().optional(),
  travel_minutes: count.optional(),
  basket_prep_minutes: count.optional(),
  distance_km: z.number().nonnegative().nullable().optional(),
  availability: label.optional(),
  spice_level: count.max(5),
  restaurant: label.optional(),
  veg_type: label,
  allergens: z.array(label),
  quantity: z.int().min(1).max(99).optional(),
});
export const traceSchema = z.object({
  type: z.literal("tool"),
  turn_id: z.uuid(),
  call_id: label,
  name: label,
  purpose: label,
  ms: count,
  count: count.optional(),
  status: z.enum(["pending", "finished", "denied", "unavailable", "second approval needed"]),
});
export const chatSchema = z
  .object({
    search_mode: z.enum(["google", "local"]),
    clock: z
      .object({
        fixed: z.boolean(),
        time: z.string().regex(/^(?:[01]\d|2[0-3]):[0-5]\d$/),
      })
      .optional(),
    reply_source: z.enum(["gemini", "local"]).optional(),
    fallback_reason: z.string().max(40).optional(),
    revision: count,
    cursor: count.optional(),
    reply: z.string().optional(),
    history: z.array(z.string()).max(8).optional(),
    activity: z.array(z.array(traceSchema).max(6)).max(8).optional(),
    search_guards: z
      .object({ diet: diet.optional(), exclude_allergens: z.array(label).optional() })
      .optional(),
    suggestions: z.boolean().optional(),
    cart: cartSchema,
    delivery: deliverySchema.optional(),
    options: z.array(optionSchema).max(4).optional(),
    has_more: z.boolean().optional(),
    card: z
      .object({
        id: z.uuid(),
        version: count,
        expires_at: z.iso.datetime({ offset: true }),
        stage: z.union([z.literal(1), z.literal(2)]),
        high: z.boolean(),
        destination: label,
      })
      .nullish(),
    recent: z.array(z.uuid()).max(5).optional(),
    orders: z.record(z.uuid(), orderSchema).optional(),
  })
  .refine((s) => !s.card || (s.card.version === s.cart.version && s.cart.can_preview));
export const streamErrorSchema = z.object({ type: z.literal("error"), code: label });
export const updateSchema = z.discriminatedUnion("type", [
  traceSchema,
  z.object({ type: z.literal("text"), text: z.string() }),
  z.object({ type: z.literal("final"), state: chatSchema }),
  streamErrorSchema,
]);
export type Chat = z.infer<typeof chatSchema>;
export type Cart = z.infer<typeof cartSchema>;
export type Trace = z.infer<typeof traceSchema>;
export type Order = z.infer<typeof orderSchema>;
export type Item = z.infer<typeof itemSchema>;
export type Update = z.infer<typeof updateSchema>;
