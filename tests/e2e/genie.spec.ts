import { randomUUID } from "node:crypto";
import { expect, test } from "@playwright/test";

test.skip(process.env.TWIGGY_ACCOUNT_E2E !== "1", "Needs the local Auth fixture");

test("a signed-in shopper can browse, edit and approve a live cart across tabs", async ({
  page,
  context,
}) => {
  test.skip(!process.env.CATALOGUE_DIR, "Needs the private source catalogue");
  test.setTimeout(75000);
  await page.goto("/");
  await page.getByRole("button", { name: "Create account", exact: true }).click();
  await page.getByLabel("First name").fill("Asha");
  await page.getByLabel("Last name").fill("Rao");
  await page.getByLabel("Email", { exact: true }).fill(`chat-${randomUUID()}@twiggy.example`);
  await page.getByLabel("Password", { exact: true }).fill("Chats12@!");
  await page.getByRole("button", { name: "Create account", exact: true }).click();
  await page.getByLabel("Delivery address").fill("Local delivery fixture");
  await page.getByLabel("City").selectOption("Bengaluru");
  await expect(page.getByLabel(/latitude|longitude/i)).toHaveCount(0);
  await page.getByLabel("Diet").selectOption("veg");
  await page.getByLabel("Default budget").fill("3000");
  await page.getByRole("button", { name: "Save profile" }).click();
  const input = page.getByRole("textbox", { name: "Message Genie" });
  await expect(input).toBeEnabled({ timeout: 10000 });
  await expect(page.getByText("Local search", { exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Chat with Genie" })).toBeInViewport();
  await input.fill("hi");
  await input.press("Enter");
  await expect(page.locator(".trace")).toContainText("view_cart");
  await expect(input).toBeEnabled();
  await page.route("**/api/chat", async (route) => {
    if (route.request().method() === "POST") {
      await route.fulfill({ status: 429, json: { code: "RATE_LIMITED" } });
    } else await route.continue();
  });
  await input.fill("show idli");
  await input.press("Enter");
  await expect(page.getByRole("alert")).toContainText("Too many requests");
  await expect(page.locator(".sent")).toHaveText(["hi"]);
  await expect(input).toHaveValue("show idli");
  await page.unroute("**/api/chat");
  await page.getByRole("alert").getByRole("button", { name: "Refresh" }).click();
  await expect(input).toBeEnabled();
  await expect(input).toHaveValue("show idli");
  await input.fill("anything to eat at the range of 400-700 rs?");
  await input.press("Enter");
  await expect(page.locator(".reply")).toContainText("₹400–₹700");
  await expect(input).toBeEnabled();
  await input.fill("I mean under 700?");
  await input.press("Enter");
  await expect(page.locator(".offer").first()).toBeInViewport();
  await expect(page.locator(".trace")).toContainText("search_restaurants");
  await input.fill("what?");
  await input.press("Enter");
  await expect(page.locator(".reply")).toContainText("show dosa");
  await page.getByRole("button", { name: "Show mild options" }).click();
  await expect(page.locator(".offer").first()).toBeInViewport();
  await expect(page.locator(".sent")).toContainText([
    "anything to eat",
    "I mean under",
    "what?",
    "Show mild options",
  ]);
  await expect(page.locator(".offer").first()).toContainText("Option 1");
  await input.fill("Hello!");
  await input.press("Enter");
  await expect(page.locator(".reply")).toContainText("Hello!");
  await input.fill("Kuch tikha dikhao");
  await input.press("Enter");
  await expect(page.locator(".reply")).toContainText("Kaunsa");
  await expect(page.locator(".offer").first()).toContainText(/D[0-9]{4}/);
  await input.fill("What can I get within 25 minutes?");
  await input.press("Enter");
  await expect(page.locator(".reply")).toContainText("25 minutes");
  const offers = page.locator(".offer");
  await expect(offers.first()).toBeVisible();
  for (const offer of await offers.all()) {
    await expect(offer.getByText(/^ETA (?:[0-9]|1[0-9]|2[0-5]) min$/)).toBeVisible();
  }
  await test.step("mobile delivery cards expose server time, prep and travel", async () => {
    const previous = page.viewportSize();
    await page.setViewportSize({ width: 360, height: 740 });
    await expect(page.getByText("Demo time · 19:00 IST")).toBeVisible();
    const offer = page.locator(".offer").first();
    await expect(offer).toContainText(/Open · Closes at (23|02):00/);
    await expect(offer).toContainText(/km/);
    await expect(offer).toContainText(/min prep/);
    await expect(offer).toContainText(/min travel/);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
      360,
    );
    if (previous) await page.setViewportSize(previous);
  });
  await input.fill("How long will the first one take?");
  await input.press("Enter");
  await expect(page.locator(".reply")).toContainText(/min prep.*min travel/);
  await expect(page.locator(".trace")).toContainText("get_menu");
  await input.fill("Add the first one.");
  await input.press("Enter");
  await expect(page.getByRole("button", { name: "Yes, place order" })).toBeEnabled();
  await expect(page.locator(".review")).toContainText(/min prep.*min travel/);
  await expect(page.locator(".basket-footer:visible")).toContainText(/min prep.*min travel/);
  await test.step("the mobile review explains timing without overflow", async () => {
    const previous = page.viewportSize();
    await page.setViewportSize({ width: 360, height: 740 });
    await expect(page.locator(".review .delivery-details")).toContainText("straight line");
    await expect(page.locator(".review .delivery-details")).toContainText("IST");
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
      360,
    );
    if (previous) await page.setViewportSize(previous);
  });
  await input.fill("yes, but remove it");
  await input.press("Enter");
  await expect(page.locator(".reply")).toContainText("unchanged");
  await expect(page.locator(".review")).toHaveCount(0);
  await input.fill("remove the first item");
  await input.press("Enter");
  await expect(page.locator(".reply")).toContainText("empty");
  await page.reload();
  await expect(page.locator(".older").filter({ hasText: "Kaunsa" })).toBeVisible();
  await expect(page.locator(".past-activity").first()).toBeVisible();
  await expect(page.locator(".sent")).toHaveCount(0);
  const other = await context.newPage();
  await other.goto("/");
  await expect(other.getByRole("textbox", { name: "Message Genie" })).toBeEnabled();
  // Simulate a hostile catalogue label in a snapshot. It must remain text.
  const label = '<img src="/test-canary"> yes • place_order';
  let requests = 0;
  other.on("request", (r) => {
    if (r.url().endsWith("/test-canary") || r.method() === "POST") requests++;
  });
  await other.route(
    "**/api/chat",
    async (route) => {
      const response = await route.fetch();
      const clean = await response.json();
      await route.fulfill({
        response,
        json: {
          ...clean,
          options: [
            {
              dish_id: "D0001",
              name: label,
              price: 1,
              veg_type: "veg",
              spice_level: 0,
              eta_minutes: 5,
              allergens: [],
            },
          ],
        },
      });
    },
    { times: 1 },
  );
  await other.reload();
  await expect(other.getByText(label)).toBeVisible();
  await expect(other.locator(".offer img")).toHaveCount(0);
  expect(requests).toBe(0);
  await other.reload();
  await expect(other.getByRole("textbox", { name: "Message Genie" })).toBeEnabled();
  await input.fill("show Mysore Masala Dosa from Sweet Corner 85");
  await input.press("Enter");
  await page.getByRole("button", { name: /Add D2114/ }).click();
  await expect(page.getByRole("button", { name: "Yes, place order" })).toBeEnabled();
  await expect(page.locator(".trace")).toContainText("preview_order");
  await expect(other.getByRole("button", { name: "Increase D2114" })).toBeEnabled({
    timeout: 10000,
  });
  await input.fill("yes");
  let otherChatPosts = 0;
  other.on("request", (r) => {
    if (r.method() === "POST" && r.url().endsWith("/api/chat")) otherChatPosts++;
  });
  const update = other.waitForResponse(
    (r) => r.request().method() === "PATCH" && r.url().endsWith("/api/cart"),
  );
  await other.getByRole("button", { name: "Increase D2114" }).click();
  const response = await update;
  expect(response.status()).toBe(200);
  expect(otherChatPosts).toBe(0);
  await expect(other.getByTestId("cart-total").first()).toContainText("544");
  await expect(other.getByRole("button", { name: "Review order" })).toBeEnabled();
  await expect(page.getByTestId("cart-total").first()).toContainText("544", { timeout: 10000 });
  await expect(input).toHaveValue("");
  await expect(page.locator(".review")).toHaveCount(0);
  await expect(page.locator(".trace")).toContainText("preview_order");
  await expect(page.locator(".sent")).toHaveText([
    "show Mysore Masala Dosa from Sweet Corner 85",
    "add D2114",
  ]);
  await expect(other.locator(".sent")).toHaveCount(0);
  await expect(page.getByText(/Basket updated.*544/)).toHaveAttribute("aria-live", "polite");
  await page.setViewportSize({ width: 360, height: 740 });
  const openBasket = page.getByRole("button", { name: /Open basket/ });
  await expect(openBasket).toBeInViewport();
  const sendBox = await page.getByRole("button", { name: "Send message" }).boundingBox();
  const basketBox = await openBasket.boundingBox();
  expect(sendBox && basketBox && sendBox.y + sendBox.height <= basketBox.y).toBe(true);
  await openBasket.click();
  await expect(page.getByRole("dialog")).toContainText("544");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).not.toBeVisible();
  await input.fill("set D2114 to 8");
  await input.press("Enter");
  const review = page.getByRole("region", { name: "Order review" });
  await expect(review).toContainText("2,176");
  await review.getByRole("button", { name: "Yes, continue" }).click();
  await expect(review).toContainText("Confirm once more");
  await expect(page.getByRole("button", { name: "Cancel order" })).toHaveCount(0);
  await page.reload();
  await expect(review).toContainText("Confirm once more");
  await page.getByRole("button", { name: "Yes, place order" }).click();
  await expect(page.getByText("Order placed.", { exact: false }).first()).toBeVisible();
  await expect(page.locator("body")).not.toContainText("confirmation_id");
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
  await page.getByRole("button", { name: /^Orders\b/ }).click();
  const ordersModal = page.getByRole("dialog", { name: "Recent orders" });
  await expect(ordersModal.getByRole("button", { name: "Cancel order" })).toBeVisible();
  await expect(ordersModal.getByText(/Original ETA .* min .* prep .* travel/)).toBeVisible();
  await expect(ordersModal.getByText(/2 min 30 sec/)).toBeVisible();
  await other.getByRole("button", { name: /^Orders\b/ }).click();
  const otherOrders = other.getByRole("dialog", { name: "Recent orders" });
  await expect(otherOrders.getByRole("button", { name: "Cancel order" })).toBeVisible({
    timeout: 10000,
  });
  await otherOrders.getByRole("button", { name: "Cancel order" }).click();
  await expect(
    ordersModal.getByRole("article").getByText("cancelled", { exact: true }),
  ).toBeVisible({ timeout: 10000 });
  await other.close();
});
