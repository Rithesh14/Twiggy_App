import { describe, expect, it } from "vitest";
import { profileOutput } from "../src/profile.ts";

const valid = {
  city: "Bengaluru",
  diet: "veg",
  budget: 500.29,
  allergens: ["peanut", "tree_nut"],
  address: "Test address",
  latitude: 12.9,
  longitude: 77.6,
  locationSource: "address",
};
describe("browser profile response", () => {
  it("reads the API amount as rupees and supports an unset profile or no budget", () => {
    expect(profileOutput.parse(valid)).toEqual(valid);
    expect(profileOutput.parse({ ...valid, budget: null })).toEqual({ ...valid, budget: null });
    expect(profileOutput.parse(null)).toBeNull();
  });
  it.each([
    { city: " " },
    { city: "Goa" },
    { diet: "vegan" },
    { allergens: ["nuts"] },
    { allergens: "peanut" },
    { budget: -1 },
    { budget: 1.234 },
    { budget: "1" },
    { budget: undefined },
    { budget: 21474836.48 },
    { userId: "foreign" },
  ])("rejects invalid profile fields %j", (change) => {
    expect(profileOutput.safeParse({ ...valid, ...change }).success).toBe(false);
  });
});
