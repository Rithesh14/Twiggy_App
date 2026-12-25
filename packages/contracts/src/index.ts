import { z } from "zod";

export const healthSchema = z.strictObject({ status: z.literal("ok") });
export { allergens, cities, diets, profileOutput, sessionOutput, type Profile } from "./profile.ts";
export * from "./chat.ts";
