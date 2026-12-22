import { randomUUID } from "node:crypto";
import { expect, test } from "@playwright/test";

test.skip(process.env.TWIGGY_ACCOUNT_E2E !== "1", "Run with the disposable integration stack.");
const password = "Local test password 2026";
const email = () => `playwright-${randomUUID()}@twiggy.example`;

test("creates an account, persists profile edits, handles bad credentials and isolates a second session", async ({
  page,
  browser,
}, info) => {
  const origin = String(info.project.use.baseURL);
  const a = email();
  await page.goto("/");
  await page.getByRole("button", { name: "Create account", exact: true }).click();
  await page.getByLabel("Email", { exact: true }).fill(a);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Create account", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Your profile" })).toBeVisible();
  await page.getByLabel("Delivery address").fill("12 Playwright Lane");
  await page.getByLabel("City").selectOption("Bengaluru");
  await page.getByLabel("Latitude").fill("12.9716");
  await page.getByLabel("Longitude").fill("77.5946");
  await page.getByLabel("Diet").selectOption("jain");
  await page.getByLabel("Default budget").fill("500.29");
  await page.getByRole("checkbox", { name: "peanut" }).check();
  await page.getByRole("button", { name: "Save profile" }).click();
  await expect(page.getByText("Profile saved.")).toBeVisible();
  await page.reload();
  await expect(page.getByLabel("Delivery address")).toHaveValue("12 Playwright Lane");
  await expect(page.getByRole("checkbox", { name: "peanut" })).toBeChecked();
  const current = await page.request.get("/api/cart");
  expect(current.status()).toBe(200);
  expect(await current.json()).toMatchObject({
    cart: { items: [], version: 0, can_preview: false },
  });

  const other = await browser.newContext();
  try {
    const second = await other.newPage();
    await second.goto(origin);
    await second.getByRole("button", { name: "Create account", exact: true }).click();
    await second.getByLabel("Email", { exact: true }).fill(email());
    await second.getByLabel("Password", { exact: true }).fill(password);
    await second.getByRole("button", { name: "Create account", exact: true }).click();
    await expect(second.getByRole("heading", { name: "Your profile" })).toBeVisible();
    await expect(second.getByLabel("Delivery address")).toHaveValue("");
  } finally {
    await other.close();
  }

  const signedOut = page.waitForResponse("**/api/auth/logout");
  await page.getByRole("button", { name: "Sign out" }).click();
  expect((await signedOut).status()).toBe(204);
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  expect((await page.request.get("/api/cart")).status()).toBe(401);
  await page.getByLabel("Email", { exact: true }).fill(a);
  await page.getByLabel("Password", { exact: true }).fill("wrong");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("alert")).toHaveText("Check your email and password.");
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByLabel("Delivery address")).toHaveValue("12 Playwright Lane");
});

test("a signed-in browser can add an eligible source item and cannot bypass its cap", async ({
  page,
}) => {
  test.skip(!process.env.CATALOGUE_DIR, "Requires the private catalogue in the test database");
  await page.goto("/");
  await page.getByRole("button", { name: "Create account", exact: true }).click();
  await page.getByLabel("Email", { exact: true }).fill(email());
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Create account", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Your profile" })).toBeVisible();
  const result = await page.evaluate(async () => {
    const write = (url: string, method: string, body: object) =>
      fetch(url, {
        method,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
    const profile = await write("/api/profile", "PUT", {
      city: "Bengaluru",
      diet: "veg",
      allergens: ["peanut"],
      budget: 500,
      address: "Test",
      latitude: 12.97,
      longitude: 77.59,
    });
    const listing = await fetch(
      "/api/restaurants?restaurant_name=Sweet%20Corner%2085&query=Mysore%20Masala%20Dosa&max_total=300&strict_under=true",
    );
    const dish = (await listing.json()).restaurants[0].matches[0];
    const added = await write("/api/cart", "PATCH", {
      dish_id: dish.dish_id,
      expected_version: 0,
      request_id: "first",
      constraints: { max_total: 300, strict_under: true },
    });
    const denied = await write("/api/cart", "PATCH", {
      dish_id: dish.dish_id,
      operation: "set",
      quantity: 2,
      expected_version: 1,
    });
    return {
      profile: profile.status,
      added: added.status,
      denied: denied.status,
      reason: (await denied.json()).code,
    };
  });
  expect(result).toEqual({ profile: 200, added: 200, denied: 422, reason: "BUDGET_EXCEEDED" });
  await page.reload();
  expect(await (await page.request.get("/api/cart")).json()).toMatchObject({
    cart: { version: 1, total: 272, items: [{ dish_id: "D2114", quantity: 1 }] },
  });
  // Exercise the browser session and real origin without returning the challenge to the runner.
  const receipt = await page.evaluate(async () => {
    const order = async (path: string, body: object) =>
      (
        await fetch(`/api/orders/${path}`, {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify(body),
        })
      ).json();
    const q = await order("preview", { expected_version: 1 });
    if (!q.ok || q.cart.total !== 272 || q.requires_second_confirmation)
      throw new Error("Unexpected preview");
    const placed = await order("place", {
      confirmation_id: q.confirmation_id,
      request_id: "browser-confirm",
    });
    const recovered = await order("track", { order_id: "request:browser-confirm" });
    const cancelled = await order("cancel", { order_id: placed.order.order_id });
    return {
      placed: placed.order.status,
      matched: recovered.order.order_id === placed.order.order_id,
      cancelled: cancelled.order.status,
    };
  });
  expect(receipt).toEqual({ placed: "PLACED", matched: true, cancelled: "CANCELLED" });
  await page.reload();
  expect(await (await page.request.get("/api/cart")).json()).toMatchObject({
    cart: { version: 2, total: 0, items: [] },
  });
});
