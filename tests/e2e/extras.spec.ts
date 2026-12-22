import { randomUUID } from "node:crypto";
import { expect, test, type Page } from "@playwright/test";

test.skip(process.env.TWIGGY_ACCOUNT_E2E !== "1", "Needs local Auth");

async function ready(page: Page) {
  await page.goto("/");
  await page.getByRole("button", { name: "Create account", exact: true }).click();
  await page.getByLabel("Email", { exact: true }).fill(`extra-${randomUUID()}@twiggy.example`);
  await page.getByLabel("Password", { exact: true }).fill("Local chat password 2026");
  await page.getByRole("button", { name: "Create account", exact: true }).click();
  await page.getByLabel("Delivery address").fill("Private test address");
  await page.getByLabel("City").selectOption("Bengaluru");
  await page.getByLabel("Latitude").fill("12.97");
  await page.getByLabel("Longitude").fill("77.59");
  await page.getByLabel("Diet").selectOption("veg");
  await page.getByLabel("Default budget").fill("3000");
  await page.getByRole("button", { name: "Save profile" }).click();
  await expect(page.getByLabel("Message Genie")).toBeEnabled();
}
test("voice drafts stay editable, denied input is safe, memory is opt-in", async ({ page }) => {
  await page.addInitScript(() => {
    class Recognition {
      processLocally = false;
      onresult?: (e: unknown) => void;
      onerror?: (e: unknown) => void;
      onend?: () => void;
      start() {
        if (!this.processLocally) throw Error("Remote processing forbidden");
        if (sessionStorage.getItem("denied")) this.onerror?.({ error: "not-allowed" });
        else this.onresult?.({ results: [{ 0: { transcript: "yes" }, isFinal: true }] });
        this.onend?.();
      }
      abort() {}
      stop() {}
    }
    Object.defineProperty(window, "SpeechRecognition", { value: Recognition, configurable: true });
    Object.defineProperty(window, "speechSynthesis", {
      value: {
        getVoices: () => [{ localService: true, lang: "en-IN" }],
        speak: (msg: { text: string }) => sessionStorage.setItem("spoken", msg.text),
        cancel: () => sessionStorage.setItem("muted", "1"),
      },
    });
    Object.defineProperty(window, "SpeechSynthesisUtterance", {
      value: class {
        text: string;
        constructor(text: string) {
          this.text = text;
        }
      },
    });
  });
  await ready(page);
  let posts = 0;
  page.on("request", (r) => {
    if (r.url().endsWith("/api/chat") && r.method() === "POST") posts++;
  });
  await page.getByRole("button", { name: "Voice input" }).click();
  await page.getByRole("button", { name: "Start listening" }).click();
  await expect(page.getByLabel("Message Genie")).toHaveValue("yes");
  expect(posts).toBe(0);
  await page.getByLabel("Message Genie").fill("");
  await page.evaluate(() => sessionStorage.setItem("denied", "1"));
  await page.getByRole("button", { name: "Start listening" }).click();
  await expect(page.getByText(/Microphone access denied/)).toBeVisible();
  await expect(page.getByLabel("Message Genie")).toBeEnabled();
  await page.getByRole("button", { name: "My usual" }).click();
  await page.getByRole("button", { name: "Enable suggestions" }).click();
  await page.getByRole("button", { name: "Clear history" }).click();
  await page.getByRole("button", { name: "Disable suggestions" }).click();
  await expect(page.getByRole("button", { name: "Enable suggestions" })).toBeVisible();
  await page.keyboard.press("Escape");
  await page.evaluate(() =>
    Object.defineProperty(window, "SpeechRecognition", { value: class {} }),
  );
  await page.getByRole("button", { name: "Start listening" }).click();
  await expect(page.getByText(/On-device voice is unavailable/)).toBeVisible();
  if (process.env.CATALOGUE_DIR) {
    const input = page.getByLabel("Message Genie");
    await input.fill("show Mysore Masala Dosa from Sweet Corner 85");
    await input.press("Enter");
    await page.getByRole("button", { name: /Add D2114/ }).click();
    await expect(page.getByRole("button", { name: "Yes, place order" })).toBeEnabled();
    await page.getByRole("button", { name: "Voice input" }).click();
    await page.getByRole("button", { name: "Read preview" }).click();
    expect(await page.evaluate(() => sessionStorage.getItem("spoken"))).toMatch(
      /272 rupees.*\d+ minutes.*confirm/,
    );
    await page.getByRole("button", { name: "Mute" }).click();
    expect(await page.evaluate(() => sessionStorage.getItem("muted"))).toBe("1");
    await page.evaluate(() => {
      window.speechSynthesis.getVoices = () => [];
    });
    await page.getByRole("button", { name: "Read preview" }).click();
    await expect(page.getByText(/No local English voice/)).toBeVisible();
    expect(posts).toBe(2);
  }
});
test("local language selection, partial speech and interruption keep the draft safe", async ({
  page,
}) => {
  await page.addInitScript(() => {
    class Recognition {
      lang = "";
      processLocally = false;
      onresult?: (e: unknown) => void;
      onerror?: (e: unknown) => void;
      onend?: () => void;
      start() {
        if (!this.processLocally) throw Error("no remote");
        sessionStorage.setItem("lang", this.lang);
        const mode = sessionStorage.getItem("mode");
        if (mode === "missing") this.onerror?.({ error: "language-not-supported" });
        else if (mode === "throw") throw new DOMException("blocked", "NotAllowedError");
        else if (mode === "multiple") {
          this.onresult?.({ results: [{ 0: { transcript: "yes" }, isFinal: true }] });
          this.onresult?.({
            results: [
              { 0: { transcript: "yes" }, isFinal: true },
              { 0: { transcript: "but add rice" }, isFinal: true },
            ],
          });
        } else if (mode === "partial") {
          this.onresult?.({ results: [{ 0: { transcript: "yes" }, isFinal: false }] });
          window.addEventListener(
            "late",
            () => this.onresult?.({ results: [{ 0: { transcript: "yes" }, isFinal: true }] }),
            { once: true },
          );
          return;
        } else this.onresult?.({ results: [{ 0: { transcript: "दो इडली" }, isFinal: true }] });
        this.onend?.();
      }
      abort() {
        sessionStorage.setItem("aborted", "1");
      }
    }
    Object.defineProperty(window, "SpeechRecognition", { value: undefined });
    Object.defineProperty(window, "webkitSpeechRecognition", { value: Recognition });
  });
  await page.setViewportSize({ width: 360, height: 760 });
  await ready(page);
  const input = page.getByLabel("Message Genie");
  const start = page.getByRole("button", { name: "Start listening" });
  await page.getByRole("button", { name: "Voice input" }).click();
  await page.getByLabel("Speech language").selectOption("hi-IN");
  await page.evaluate(() => sessionStorage.setItem("mode", "missing"));
  await start.click();
  await expect(page.getByText(/language pack/i)).toBeVisible();
  await page.evaluate(() => sessionStorage.setItem("mode", "throw"));
  await start.click();
  await expect(page.getByText(/Microphone access denied/)).toBeVisible();
  await page.evaluate(() => sessionStorage.setItem("mode", "partial"));
  await start.click();
  await expect(input).toHaveValue("");
  await page.getByRole("button", { name: "Stop listening" }).click();
  await page.evaluate(() => window.dispatchEvent(new Event("late")));
  await expect(input).toHaveValue("");
  expect(await page.evaluate(() => sessionStorage.getItem("aborted"))).toBe("1");
  await start.click();
  await input.fill("keep this draft");
  await expect(start).toBeDisabled();
  await page.evaluate(() => window.dispatchEvent(new Event("late")));
  await expect(input).toHaveValue("keep this draft");
  await input.fill("");
  await page.evaluate(() => sessionStorage.setItem("mode", "multiple"));
  await start.click();
  await expect(input).toHaveValue("yes but add rice");
  await input.fill("");
  await page.evaluate(() => sessionStorage.removeItem("mode"));
  await start.click();
  expect(await page.evaluate(() => sessionStorage.getItem("lang"))).toBe("hi-IN");
  await expect(input).toHaveValue("दो इडली");
  await expect(input).toBeFocused();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});
test("independent accounts share contributions and the owner reviews changes", async ({
  page,
  browser,
}) => {
  test.skip(!process.env.CATALOGUE_DIR, "Requires the private catalogue");
  test.setTimeout(65000);
  const guest = await browser.newPage();
  await ready(page);
  await ready(guest);
  await page.getByRole("button", { name: "Group order" }).click();
  const panel = page.getByRole("dialog", { name: "Group order" });
  await panel.getByLabel("Restaurant").selectOption("R085");
  await panel.getByRole("button", { name: "Start group" }).click();
  const invite = await panel.getByLabel("Invite link").inputValue();
  await guest.goto(invite);
  const join = guest.getByRole("dialog", { name: "Group order" });
  await join.getByLabel(/share food restrictions/).check();
  await join.getByRole("button", { name: "Join group" }).click();
  await join.getByRole("button", { name: "Add D2114" }).click();
  await expect(panel.getByText("Group total ₹272")).toBeVisible({ timeout: 9000 });
  await expect(panel.getByText(/2 of 8 members/)).toBeVisible();
  await expect(join.getByRole("button", { name: "Review group" })).toHaveCount(0);
  await expect(join).not.toContainText("Private test address");
  await panel.getByRole("button", { name: "Review group" }).click();
  await expect(panel.getByRole("button", { name: "Confirm group order" })).toBeVisible();
  await join.getByRole("button", { name: "Add D2114" }).click();
  await expect(panel.getByText("Group total ₹544")).toBeVisible({ timeout: 9000 });
  await expect(panel.getByText(/changed from ₹272 to ₹544/)).toBeVisible();
  await expect(panel.getByRole("button", { name: "Confirm group order" })).toHaveCount(0);
  await join.getByRole("button", { name: "Decrease mine D2114" }).click();
  await expect(panel.getByText("Group total ₹272")).toBeVisible({ timeout: 9000 });
  await join.getByRole("button", { name: "Increase mine D2114" }).click();
  await expect(panel.getByText("Group total ₹544")).toBeVisible({ timeout: 9000 });
  const pending = page.waitForRequest((r) => r.url().endsWith("/api/orders/preview"));
  await panel.getByRole("button", { name: "Review group" }).click();
  const confirm = panel.getByRole("button", { name: "Confirm group order" });
  await expect(confirm).toBeVisible();
  const otherReview = await page.request.post("/api/orders/preview", {
    headers: { Origin: new URL(page.url()).origin },
    data: (await pending).postDataJSON(),
  });
  expect(otherReview.ok()).toBe(true);
  await expect(panel.getByText(/review was replaced/)).toBeVisible({ timeout: 9000 });
  await expect(confirm).toHaveCount(0);
  await panel.getByRole("button", { name: "Review group" }).click();
  await confirm.click();
  await expect(panel.getByText(/Group order placed/)).toBeVisible();
  await expect(join.getByText(/Group unavailable/)).toBeVisible({ timeout: 9000 });
  await expect(join.getByText(/Group total/)).toHaveCount(0);
  await guest.close();
});
