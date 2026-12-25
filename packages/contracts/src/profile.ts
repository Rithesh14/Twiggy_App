import { z } from "zod";

export const cities = ["Bengaluru", "Chennai", "Delhi", "Hyderabad", "Mumbai", "Pune"] as const;
export const diets = ["veg", "jain", "eggetarian", "nonveg"] as const;
export const allergens = [
  "dairy",
  "egg",
  "gluten",
  "peanut",
  "shellfish",
  "soy",
  "tree_nut",
] as const;

export const profileOutput = z
  .strictObject({
    city: z.enum(cities),
    diet: z.enum(diets),
    allergens: z.array(z.enum(allergens)),
    budget: z.number().min(0).max(21474836.47).multipleOf(0.01).nullable(),
    address: z.string().trim().min(1).max(400).nullable(),
    latitude: z.number().min(-90).max(90),
    longitude: z.number().min(-180).max(180),
    locationSource: z.enum(["address", "city_median"]),
  })
  .nullable();
export const sessionOutput = z.strictObject({ authenticated: z.boolean() });
export type Profile = NonNullable<z.output<typeof profileOutput>>;
