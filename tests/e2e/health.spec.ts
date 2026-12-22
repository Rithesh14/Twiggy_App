import { expect, test } from "@playwright/test";

test("an unavailable session service offers a retry without losing the page", async ({ page }) => {
  await page.route(
    "**/api/auth/session",
    async (route) => route.fulfill({ status: 503, json: { error: "SERVICE_UNAVAILABLE" } }),
    { times: 1 },
  );
  await page.goto("/");
  await expect(page.getByRole("alert")).toContainText("Account service");
  await page.route("**/api/auth/session", async (route) =>
    route.fulfill({ json: { authenticated: false } }),
  );
  await page.getByRole("button", { name: "Retry account" }).click();
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await expect(page.getByText(/simulation.*no real/i)).toBeVisible();
});

test("a failed probe can recover through the API proxy", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 });
  await page.route("**/healthz", (route) => route.fulfill({ status: 503 }), { times: 1 });
  await page.goto("/");
  await expect(page.getByRole("status")).toHaveText("API unavailable");
  await page.getByRole("button", { name: "Check again" }).press("Enter");
  await expect(page.getByRole("status")).toHaveText("API online");
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
});

test("a 200 response with an unexpected payload cannot signal health", async ({ page }) => {
  await page.route("**/healthz", (route) => route.fulfill({ json: { status: "unknown" } }));
  await page.goto("/");
  await expect(page.getByRole("status")).toHaveText("API unavailable");
});
