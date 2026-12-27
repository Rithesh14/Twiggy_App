import { expect, test, type Page } from "@playwright/test";

// Reuse the existing signed-in profile. The full suite already needs ten
// registrations, the server's per-minute limit for a single browser host.
export async function checkLocation(page: Page) {
  const context = page.context();
  await test.step("location requires confirmation, survives reload and can be removed", async () => {
    await page.route("**/api/location/reverse", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ resolved: false, address: null, city: null, raw_city: null }),
      }),
    );
    await context.grantPermissions(["geolocation"]);
    // Avoid the synthetic Bengaluru fixture center (12.97, 77.59) when CATALOGUE_DIR is unset.
    const point = { latitude: 12.98, longitude: 77.61 };
    await context.setGeolocation({ ...point, accuracy: 45 });
    const locate = page.getByRole("button", { name: "Use my current location" });
    const save = page.getByRole("button", { name: "Save profile" });
    const confirm = page.getByRole("button", { name: "Confirm delivery location" });
    await expect(confirm).toHaveCount(0);
    await locate.click();
    await expect(save).toBeDisabled();
    await expect(confirm).toBeVisible();
    await expect(page.getByText(/Near 12\.9800, 77\.6100/)).toBeVisible();
    await page.getByLabel("Delivery address").fill("Changed destination");
    await expect(confirm).toHaveCount(0);
    await locate.click();
    await confirm.click();
    await expect(page.getByText(/Location confirmed/)).toBeVisible();
    await save.click();
    await expect(page.getByText("Profile saved.")).toBeVisible();
    await page.reload();
    await page.getByRole("button", { name: "Edit profile" }).click();
    const profile = async () => (await page.request.get("/api/profile")).json();
    expect(await profile()).toMatchObject({ ...point, locationSource: "address" });
    await page.getByRole("button", { name: "Use city estimate" }).click();
    await save.click();
    await expect(page.getByText("Profile saved.")).toBeVisible();
    expect(await profile()).toMatchObject({
      address: "Changed destination",
      locationSource: "city_median",
    });
    await page.unroute("**/api/location/reverse");
  });
  await test.step("reverse geocode shows detected location and updates address and city", async () => {
    await page.getByRole("button", { name: "Edit profile" }).click();
    await context.grantPermissions(["geolocation"]);
    await context.setGeolocation({ latitude: 12.9716, longitude: 77.5946, accuracy: 35 });
    await page.route("**/api/location/reverse", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          resolved: true,
          address: "Vittal Mallya Road, Sampangirama Nagar, Bengaluru 560027",
          city: "Bengaluru",
          raw_city: "Bengaluru",
        }),
      }),
    );
    await page.getByLabel("City").selectOption("Mumbai");
    await page.getByRole("button", { name: "Use my current location" }).click();
    await expect(
      page.getByText("Vittal Mallya Road, Sampangirama Nagar, Bengaluru 560027"),
    ).toBeVisible();
    await expect(page.getByText(/OpenStreetMap contributors/)).toBeVisible();
    await page.getByRole("button", { name: "Confirm delivery location" }).click();
    await expect(page.getByLabel("Delivery address")).toHaveValue(
      "Vittal Mallya Road, Sampangirama Nagar, Bengaluru 560027",
    );
    await expect(page.getByLabel("City")).toHaveValue("Bengaluru");
    await page.unroute("**/api/location/reverse");

    await page.route("**/api/location/reverse", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          resolved: true,
          address: "Panvel 412026",
          city: "Mumbai",
          raw_city: "Panvel",
          nearest: true,
          distance_km: 26.9,
        }),
      }),
    );
    await page.getByRole("button", { name: "Use my current location" }).click();
    await expect(
      page.getByText(/Nearest delivery city: Mumbai \(~26\.9 km from Panvel\)/i),
    ).toBeVisible();
    await page.getByRole("button", { name: "Confirm delivery location" }).click();
    await expect(page.getByLabel("Delivery address")).toHaveValue("Panvel 412026");
    await expect(page.getByLabel("City")).toHaveValue("Mumbai");
    await page.getByRole("button", { name: "Use city estimate" }).click();
    await expect(
      page.getByText("City estimate selected for Mumbai. Save your profile to apply."),
    ).toBeVisible();
    await page.unroute("**/api/location/reverse");
    await page.getByRole("button", { name: "Close", exact: true }).click();
  });
  await test.step("poor accuracy and denied access leave the city estimate usable", async () => {
    await page.getByRole("button", { name: "Edit profile" }).click();
    await context.grantPermissions(["geolocation"]);
    await context.setGeolocation({ latitude: 12.97, longitude: 77.59, accuracy: 5000 });
    const locate = page.getByRole("button", { name: "Use my current location" });
    await locate.click();
    await expect(page.getByText(/too imprecise/i)).toBeVisible();
    await context.clearPermissions();
    await locate.click();
    await expect(page.getByText(/permission denied/i)).toBeVisible();
    await page.getByRole("button", { name: "Save profile" }).click();
    await expect(page.getByText(/City-based ETA/)).toBeVisible();
  });
  await test.step("an old location callback cannot overwrite a new destination", async () => {
    await page.getByRole("button", { name: "Edit profile" }).click();
    await page.evaluate(() => {
      Object.defineProperty(navigator, "geolocation", {
        configurable: true,
        value: {
          getCurrentPosition(success: PositionCallback, fail: PositionErrorCallback) {
            window.addEventListener(
              "test-position",
              () => {
                success({
                  coords: { latitude: 12.97, longitude: 77.59, accuracy: 30 },
                } as GeolocationPosition);
              },
              { once: true },
            );
            window.addEventListener(
              "test-timeout",
              () => fail({ code: 3 } as GeolocationPositionError),
              { once: true },
            );
          },
        },
      });
    });
    const locate = page.getByRole("button", { name: "Use my current location" });
    const save = page.getByRole("button", { name: "Save profile" });
    await locate.click();
    await expect(save).toBeDisabled();
    await page.getByLabel("City").selectOption("Mumbai");
    await page.evaluate(() => window.dispatchEvent(new Event("test-position")));
    await expect(save).toBeEnabled();
    await expect(page.getByRole("button", { name: "Confirm delivery location" })).toHaveCount(0);
    await locate.click();
    await page.evaluate(() => window.dispatchEvent(new Event("test-timeout")));
    await expect(page.getByText(/request timed out/)).toBeVisible();
    await expect(save).toBeEnabled();
  });
}
