import { randomUUID } from "node:crypto";
import { expect, test, type Page } from "@playwright/test";

test.skip(process.env.TWIGGY_ACCOUNT_E2E !== "1", "Needs local Auth");

async function ready(page: Page, first = "Asha", last = "Rao") {
  await page.goto("/");
  await page.getByRole("button", { name: "Create account", exact: true }).click();
  await page.getByLabel("First name").fill(first);
  await page.getByLabel("Last name").fill(last);
  await page.getByLabel("Email", { exact: true }).fill(`extra-${randomUUID()}@twiggy.example`);
  await page.getByLabel("Password", { exact: true }).fill("Chats12@!");
  await page.getByRole("button", { name: "Create account", exact: true }).click();
  await page.getByLabel("Delivery address").fill("Private test address");
  await page.getByLabel("City").selectOption("Bengaluru");
  await expect(page.getByLabel(/latitude|longitude/i)).toHaveCount(0);
  await page.getByLabel("Diet").selectOption("veg");
  await page.getByLabel("Default budget").fill("3000");
  await page.getByRole("button", { name: "Save profile" }).click();
  await expect(page.getByLabel("Message Genie")).toBeEnabled();
}
test("voice drafts stay editable, denied input is safe, memory is opt-in", async ({ page }) => {
  await page.addInitScript(() => {
    class Recognition {
      processLocally = true;
      onresult?: (e: unknown) => void;
      onerror?: (e: unknown) => void;
      onend?: () => void;
      start() {
        if (this.processLocally) throw Error("Should use immediate browser speech");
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
  await page.getByRole("button", { name: "Start voice input" }).click();
  await expect(page.getByLabel("Message Genie")).toHaveValue("yes");
  expect(posts).toBe(0);
  await page.getByLabel("Message Genie").fill("");
  await page.evaluate(() => sessionStorage.setItem("denied", "1"));
  await page.getByRole("button", { name: "Start voice input" }).click();
  await expect(page.getByText(/Microphone access denied/)).toBeVisible();
  await expect(page.getByLabel("Message Genie")).toBeEnabled();
  await page.getByRole("button", { name: "My usual" }).click();
  await page.getByRole("button", { name: "Enable suggestions" }).click();
  await page.route("**/api/memory", (route) =>
    route.request().method() === "PUT"
      ? route.fulfill({ status: 409, json: { error: "REFRESH_CHAT" } })
      : route.continue(),
  );
  await page.getByRole("button", { name: "Clear history" }).click();
  await expect(page.getByText(/Chat is updating/)).toBeVisible();
  await page.unroute("**/api/memory");
  await page.getByRole("button", { name: "Clear history" }).click();
  await page.getByRole("button", { name: "Disable suggestions" }).click();
  await expect(page.getByRole("button", { name: "Enable suggestions" })).toBeVisible();
  await page.keyboard.press("Escape");
  await page.evaluate(() =>
    Object.defineProperty(window, "SpeechRecognition", { value: class {} }),
  );
  await page.getByRole("button", { name: "Start voice input" }).click();
  await expect(page.getByText(/Voice input isn’t supported/)).toBeVisible();
  if (process.env.CATALOGUE_DIR) {
    const input = page.getByLabel("Message Genie");
    await input.fill("show Mysore Masala Dosa from Sweet Corner 85");
    await input.press("Enter");
    await page.getByRole("button", { name: /Add D2114/ }).click();
    await expect(page.getByRole("button", { name: "Yes, place order" })).toBeEnabled();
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
    await page.evaluate(() => {
      window.speechSynthesis.getVoices = () => [
        { localService: true, lang: "hi-IN" } as SpeechSynthesisVoice,
      ];
    });
    await page.getByLabel("Speech language").selectOption("hi-IN");
    await page.getByRole("button", { name: "Read preview" }).click();
    expect(await page.evaluate(() => sessionStorage.getItem("spoken"))).toMatch(/272 रुपये.*मिनट/);
    expect(posts).toBe(2);
  }
});
test("local language selection, partial speech and interruption keep the draft safe", async ({
  page,
}) => {
  await page.addInitScript(() => {
    class Recognition {
      lang = "";
      processLocally = true;
      onresult?: (e: unknown) => void;
      onerror?: (e: unknown) => void;
      onend?: () => void;
      start() {
        if (this.processLocally) throw Error("Should use immediate browser speech");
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
        } else if (mode === "trailing") {
          this.onresult?.({
            results: [
              { 0: { transcript: "show dosa" }, isFinal: true },
              { 0: { transcript: "um" }, isFinal: false },
            ],
          });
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
  const start = page.getByRole("button", { name: "Start voice input" });
  await page.getByLabel("Speech language").selectOption("hi-IN");
  await page.evaluate(() => sessionStorage.setItem("mode", "missing"));
  await start.click();
  await expect(page.getByText(/isn’t supported by your browser/i)).toBeVisible();
  await page.evaluate(() => sessionStorage.setItem("mode", "throw"));
  await start.click();
  await expect(page.getByText(/Microphone access denied/)).toBeVisible();
  await page.evaluate(() => sessionStorage.setItem("mode", "partial"));
  await start.click();
  await expect(page.getByText("yes")).toBeVisible();
  await expect(input).toHaveValue("");
  await page.getByRole("button", { name: "Cancel" }).click();
  await page.evaluate(() => window.dispatchEvent(new Event("late")));
  await expect(input).toHaveValue("");
  expect(await page.evaluate(() => sessionStorage.getItem("aborted"))).toBe("1");
  await start.click();
  await input.fill("keep this draft");
  await expect(start).toBeDisabled();
  await page.evaluate(() => window.dispatchEvent(new Event("late")));
  await expect(input).toHaveValue("keep this draft");
  await input.fill("");
  await page.evaluate(() => sessionStorage.setItem("mode", "trailing"));
  await start.click();
  await expect(input).toHaveValue("show dosa");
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
  await ready(page, "Rithesh", "Owner");
  await ready(guest, "Priya", "Sharma");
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
  await expect(panel.getByText(/Rithesh Owner/)).toBeVisible();
  await expect(panel.getByRole("button", { name: "Remove Priya Sharma" })).toBeVisible();
  await expect(join.getByText(/Priya Sharma/)).toBeVisible();
  await expect(join.getByRole("button", { name: "Review group" })).toHaveCount(0);
  await expect(join).not.toContainText("Private test address");
  await panel.getByRole("button", { name: "Review group" }).click();
  await expect(panel.getByRole("button", { name: "Confirm group order" })).toBeVisible();
  await expect(panel.getByText(/min prep.*min travel/)).toBeVisible();
  await expect(join.getByText(/min prep.*min travel/)).toHaveCount(0);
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
  await page.route("**/api/groups", (route) =>
    route.fulfill({ status: 503, json: { error: "SERVICE_UNAVAILABLE" } }),
  );
  await page.evaluate(() => window.dispatchEvent(new Event("twiggy-groups")));
  await expect(panel.getByText(/Group updates paused/)).toBeVisible();
  await expect(confirm).toBeDisabled();
  await page.unroute("**/api/groups");
  await panel.getByRole("button", { name: "Retry" }).click();
  await expect(confirm).toBeEnabled();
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
  await expect(panel.getByText(/Original ETA .* min .* prep .* travel/)).toBeVisible();
  const orderId = (await panel.locator(".review").innerText()).match(/[a-f0-9-]{36}/i)?.[0];
  expect(orderId).toBeTruthy();
  const chatSnap = await (await page.request.get("/api/chat")).json();
  expect(chatSnap.recent).toContain(orderId);
  expect(chatSnap.orders[orderId as string]).toMatchObject({ order_id: orderId, status: "PLACED" });
  const cancel = await page.request.post("/api/orders/cancel", {
    headers: { Origin: new URL(page.url()).origin },
    data: { order_id: orderId },
  });
  expect(cancel.ok()).toBe(true);
  await expect(panel.getByText(/Group order cancelled/)).toBeVisible({ timeout: 9000 });
  await expect(panel.getByRole("button", { name: "Cancel order" })).toHaveCount(0);
  await guest.close();
});

test("single mic button streams, prefers on-device speech and commits on hung stop", async ({
  page,
}) => {
  await page.addInitScript(() => {
    class Engine {
      lang = "";
      processLocally = true;
      continuous = false;
      interimResults = false;
      maxAlternatives = 0;
      onresult?: (e: unknown) => void;
      onend?: () => void;
      start() {
        sessionStorage.setItem(
          "speechConfig",
          JSON.stringify({
            local: this.processLocally,
            lang: this.lang,
            continuous: this.continuous,
            interimResults: this.interimResults,
            maxAlternatives: this.maxAlternatives,
          }),
        );
        const mode = sessionStorage.getItem("mode");
        if (mode === "hung") {
          // Simulates Chrome failing to fire onend after stop() — must still commit captured words.
          this.onresult?.({
            results: [{ 0: { transcript: "mujhe dosa chahiye" }, isFinal: false }],
          });
          return;
        }
        if (mode === "stream") {
          this.onresult?.({ results: [{ 0: { transcript: "दो मसाला" }, isFinal: false }] });
          window.addEventListener(
            "finish-stream",
            () => {
              this.onresult?.({
                results: [
                  { 0: { transcript: "   " }, isFinal: true },
                  { 0: { transcript: "दो मसाला डोसा" }, isFinal: true },
                ],
              });
              this.onend?.();
            },
            { once: true },
          );
          return;
        }
        this.onresult?.({ results: [{ 0: { transcript: "yes" }, isFinal: false }] });
        this.onend?.();
      }
      abort() {}
      stop() {
        if (sessionStorage.getItem("mode") === "stream") {
          window.dispatchEvent(new Event("finish-stream"));
        }
      }
    }
    Object.defineProperty(window, "SpeechRecognition", { value: Engine, configurable: true });
  });
  await ready(page);
  let posts = 0;
  page.on("request", (r) => {
    if (r.url().endsWith("/api/chat") && r.method() === "POST") posts++;
  });
  const input = page.getByLabel("Message Genie");
  const langSelect = page.getByLabel("Speech language");
  const mic = page.getByRole("button", { name: "Start voice input" });

  // Only Hinglish and Hindi are offered; Hinglish is default; no orb in the chat header.
  await expect(langSelect.locator("option")).toHaveText(["Hinglish", "हिन्दी (भारत)"]);
  await expect(langSelect).toHaveValue("hinglish");
  await expect(page.locator(".channel .signal-orb")).toHaveCount(0);

  // Claude Code modal exposes safe PowerShell & Bash MCP setup commands.
  await page.getByRole("button", { name: "Claude Code" }).click();
  const claudeDialog = page.getByRole("dialog", { name: "Connect Claude Code" });
  await expect(claudeDialog.locator("pre")).toContainText("/api/eval/token");
  await expect(claudeDialog.locator("pre")).toContainText("/mcp");
  await expect(claudeDialog.locator("pre")).toContainText("Remove-Variable t");
  await claudeDialog.getByRole("button", { name: "Bash / macOS / Linux" }).click();
  await expect(claudeDialog.locator("pre")).toContainText("unset t");
  await page.keyboard.press("Escape");
  await expect(claudeDialog).not.toBeVisible();

  // No package-download gate for Hindi or Hinglish.
  await langSelect.selectOption("hi-IN");
  await expect(page.getByText(/language pack/i)).toHaveCount(0);
  await expect(page.getByText(/Browser \+ Gemini/i)).toBeVisible();
  await expect(mic).toBeEnabled();

  // Automatic onend with unfinalized partial speech never fills the draft.
  await page.evaluate(() => sessionStorage.setItem("mode", "partial"));
  await mic.click();
  await expect(input).toHaveValue("");

  // Live streaming Hindi words appear immediately with the focal Signal Orb and commit on Stop.
  await page.evaluate(() => sessionStorage.setItem("mode", "stream"));
  await mic.click();
  const stageOrb = page.locator('.voice-live .signal-orb[data-state="listening"]');
  await expect(stageOrb).toBeVisible();
  const orbBox = await stageOrb.boundingBox();
  expect(orbBox?.width ?? 0).toBeGreaterThanOrEqual(120);
  await expect(page.getByText("दो मसाला")).toBeVisible();
  await expect(input).toHaveValue("");
  await page.getByRole("button", { name: "Stop listening" }).click();
  await expect(input).toHaveValue("दो मसाला डोसा");
  await expect(page.locator(".voice-live")).toHaveCount(0);
  expect(
    JSON.parse((await page.evaluate(() => sessionStorage.getItem("speechConfig"))) ?? "{}"),
  ).toEqual({
    local: false,
    lang: "hi-IN",
    continuous: true,
    interimResults: true,
    maxAlternatives: 1,
  });

  // Hinglish uses cloud en-IN under the hood so English phrases never turn into Devanagari
  // gibberish; any Devanagari emitted by en-IN is still transliterated to Roman Hinglish.
  await input.fill("");
  await langSelect.selectOption("hinglish");
  await page.evaluate(() => sessionStorage.setItem("mode", "hung"));
  await mic.click();
  await expect(page.getByText("mujhe dosa chahiye")).toBeVisible();
  await page.getByRole("button", { name: "Stop listening" }).click();
  await expect(input).toHaveValue("mujhe dosa chahiye");
  expect(
    JSON.parse((await page.evaluate(() => sessionStorage.getItem("speechConfig"))) ?? "{}").lang,
  ).toBe("en-IN");
  expect(posts).toBe(0);

  // Reload in the same signed-in session to test on-device available()/install() without an extra signup.
  await page.addInitScript(() => {
    const state = {
      packs: { "hi-IN": "downloadable" } as Record<string, string>,
      calls: [] as Array<{ lang: string; local: boolean }>,
    };
    class LocalEngine {
      lang = "";
      processLocally = false;
      onresult?: (e: unknown) => void;
      onerror?: (e: unknown) => void;
      onend?: () => void;
      static async available(opts: { langs: string[]; processLocally: boolean }) {
        if (!opts.processLocally) return "available";
        return state.packs[opts.langs[0] ?? ""] ?? "unavailable";
      }
      static async install(opts: { langs: string[]; processLocally: boolean }) {
        if (!opts.processLocally) throw new Error("Expected processLocally: true");
        const lang = opts.langs[0] ?? "";
        if (sessionStorage.getItem("failInstall") === "1") return false;
        state.packs[lang] = "available";
        return true;
      }
      start() {
        state.calls.push({ lang: this.lang, local: this.processLocally });
        if (this.processLocally && sessionStorage.getItem("evict") === "1") {
          sessionStorage.removeItem("evict");
          state.packs[this.lang] = "downloadable";
          this.onerror?.({ error: "language-not-supported" });
          return;
        }
        const phrase =
          sessionStorage.getItem("phrase") ??
          (this.lang === "hi-IN" ? "डोसा है क्या खाने को" : "show dosa");
        this.onresult?.({ results: [{ 0: { transcript: phrase }, isFinal: true }] });
        this.onend?.();
      }
      abort() {}
      stop() {}
    }
    (window as Window & { __voiceState?: typeof state }).__voiceState = state;
    Object.defineProperty(window, "SpeechRecognition", { value: LocalEngine, configurable: true });
  });
  await page.reload();
  await expect(input).toBeEnabled();
  const installBtn = page.getByRole("button", { name: "Faster on-device" });

  // Hinglish defaults to cloud en-IN (no install nag for the compact offline pack).
  await expect(installBtn).toHaveCount(0);
  await expect(page.getByText(/Smart Hinglish/i)).toBeVisible();
  await mic.click();
  await expect(input).toHaveValue("show dosa");
  await input.fill("");

  // Switching to Hindi offers Faster on-device download and works immediately via cloud.
  await langSelect.selectOption("hi-IN");
  await expect(installBtn).toBeVisible();
  await mic.click();
  await expect(input).toHaveValue("डोसा है क्या खाने को");
  await input.fill("");

  // Failed install keeps cloud fallback working cleanly.
  await page.evaluate(() => sessionStorage.setItem("failInstall", "1"));
  await installBtn.click();
  await expect(page.getByText(/Couldn’t enable on-device voice/)).toBeVisible();
  await expect(installBtn).toBeVisible();

  // Successful install switches hi-IN to low-latency on-device speech and preserves Devanagari.
  await page.evaluate(() => sessionStorage.removeItem("failInstall"));
  await installBtn.click();
  await expect(page.getByText(/On-device voice ready/)).toBeVisible();
  await expect(page.getByText(/Stays on device/)).toBeVisible();
  await mic.click();
  await expect(input).toHaveValue("डोसा है क्या खाने को");
  await input.fill("");

  // Runtime pack eviction never silently downgrades to cloud speech.
  await page.evaluate(() => sessionStorage.setItem("evict", "1"));
  await mic.click();
  await expect(page.getByText(/On-device voice unavailable/)).toBeVisible();
  await expect(input).toHaveValue("");
  await expect(installBtn).toBeVisible();

  // Re-enabling hi-IN restores on-device Devanagari, and manual toggle flips to cloud anytime.
  await page.evaluate(() => {
    const s = (window as Window & { __voiceState?: { packs: Record<string, string> } })
      .__voiceState;
    if (s) s.packs["hi-IN"] = "available";
  });
  await langSelect.selectOption("hinglish");
  await langSelect.selectOption("hi-IN");
  await expect(installBtn).toHaveCount(0);
  await expect(page.getByText(/Stays on device/)).toBeVisible();
  await mic.click();
  await expect(input).toHaveValue("डोसा है क्या खाने को");
  await input.fill("");

  await page.getByRole("button", { name: "Use browser speech" }).click();
  await expect(page.getByRole("button", { name: "Use on-device" })).toBeVisible();
  await mic.click();
  await expect(input).toHaveValue("डोसा है क्या खाने को");

  const calls = await page.evaluate(
    () => (window as Window & { __voiceState?: { calls: unknown[] } }).__voiceState?.calls,
  );
  expect(calls).toEqual([
    { lang: "en-IN", local: false },
    { lang: "hi-IN", local: false },
    { lang: "hi-IN", local: true },
    { lang: "hi-IN", local: true },
    { lang: "hi-IN", local: true },
    { lang: "hi-IN", local: false },
  ]);
  expect(posts).toBe(0);

  // Open a fresh tab in the same signed-in context (no extra signup toward the 10/min cap)
  // to verify single-stream server-voice WAV mode without starting SpeechRecognition.
  const serverPage = await page.context().newPage();
  await serverPage.addInitScript(() => {
    class ForbiddenRecognition {
      start() {
        throw new Error("SpeechRecognition must not start in serverVoice mode");
      }
      abort() {}
      stop() {}
    }
    Object.defineProperty(window, "SpeechRecognition", {
      value: ForbiddenRecognition,
      configurable: true,
    });
    const fakeTrack = { stop: () => sessionStorage.setItem("trackStopped", "1") };
    Object.defineProperty(navigator, "mediaDevices", {
      value: {
        getUserMedia: async () => ({ getTracks: () => [fakeTrack] }),
      },
      configurable: true,
    });
    const state: { cb: ((e: unknown) => void) | null } = { cb: null };
    (window as Window & { __emitWav?: () => void }).__emitWav = () => {
      const samples = new Float32Array(8000);
      for (let i = 0; i < samples.length; i++) {
        samples[i] = 0.25 * Math.sin((2 * Math.PI * 440 * i) / 16000);
      }
      state.cb?.({ inputBuffer: { getChannelData: () => samples } });
    };
    class FakeAudioContext {
      sampleRate = 16000;
      destination = {};
      async resume() {}
      async close() {}
      createMediaStreamSource() {
        return { connect: () => {}, disconnect: () => {} };
      }
      createAnalyser() {
        return {
          fftSize: 256,
          smoothingTimeConstant: 0.5,
          frequencyBinCount: 128,
          getByteTimeDomainData: (arr: Uint8Array) => arr.fill(128),
        };
      }
      createGain() {
        return { gain: { value: 0 }, connect: () => {}, disconnect: () => {} };
      }
      createScriptProcessor() {
        return {
          set onaudioprocess(fn: ((e: unknown) => void) | null) {
            state.cb = fn;
          },
          get onaudioprocess() {
            return state.cb;
          },
          connect: () => {},
          disconnect: () => {},
        };
      }
    }
    Object.defineProperty(window, "AudioContext", { value: FakeAudioContext, configurable: true });
  });
  await serverPage.route("**/api/chat", async (route) => {
    if (route.request().method() !== "GET") return route.continue();
    const res = await route.fetch();
    const body = await res.json();
    await route.fulfill({ response: res, json: { ...body, search_mode: "google" } });
  });
  let seenMime = "";
  let seenRiff = false;
  let transcribeCount = 0;
  await serverPage.route("**/api/voice/transcribe", async (route) => {
    transcribeCount++;
    const body = route.request().postDataJSON() as { audio_b64: string; mime_type: string };
    seenMime = body.mime_type;
    seenRiff = Buffer.from(body.audio_b64, "base64").subarray(0, 4).toString("ascii") === "RIFF";
    if (transcribeCount === 1) {
      await route.fulfill({ json: { ok: true, text: "khane ke liye kuch hai kya" } });
    } else {
      await route.fulfill({ json: { ok: false, reason: "empty" } });
    }
  });
  await serverPage.goto("/");
  const serverInput = serverPage.getByLabel("Message Genie");
  await expect(serverInput).toBeEnabled();
  await expect(serverPage.getByText(/Smart Hinglish · Gemini voice/)).toBeVisible();
  const serverMic = serverPage.getByRole("button", { name: "Start voice input" });
  await serverMic.click();
  await expect(serverPage.getByText(/Recording · 0:/)).toBeVisible();
  await serverPage.evaluate(() => (window as Window & { __emitWav?: () => void }).__emitWav?.());
  await serverPage.getByRole("button", { name: "Stop listening" }).click();
  await expect(serverInput).toHaveValue("khane ke liye kuch hai kya");
  expect(seenMime).toBe("audio/wav");
  expect(seenRiff).toBe(true);
  expect(await serverPage.evaluate(() => sessionStorage.getItem("trackStopped"))).toBe("1");

  // Empty response shows an honest notice without inserting garbage text.
  await serverInput.fill("");
  await serverMic.click();
  await expect(serverPage.getByText(/Recording · 0:/)).toBeVisible();
  await serverPage.evaluate(() => (window as Window & { __emitWav?: () => void }).__emitWav?.());
  await serverPage.getByRole("button", { name: "Stop listening" }).click();
  await expect(serverPage.getByText(/No speech detected/)).toBeVisible();
  await expect(serverInput).toHaveValue("");
  expect(transcribeCount).toBe(2);
  await serverPage.close();
});

test("a rejected session returns to sign-in and removes the private chat", async ({ page }) => {
  await ready(page);
  await page.route("**/api/chat", (route) =>
    route.fulfill({ status: 401, json: { error: "AUTHENTICATION_REQUIRED" } }),
  );
  await page.getByLabel("Message Genie").fill("show dosa");
  await page.getByLabel("Message Genie").press("Enter");
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await expect(page.getByRole("alert")).toContainText("session expired");
  await expect(page.getByLabel("Message Genie")).toHaveCount(0);
});

// This suite runs inside the disposable pytest shop fixture only.
if (process.env.TWIGGY_THRESHOLD_FIXTURE === "1" && process.env.TWIGGY_RELEASE_E2E !== "1") {
  for (const [id, amount, twice] of [
    ["D9505", "₹2,000", false],
    ["D9506", "₹2,000.01", true],
  ] as const) {
    test(`checkout approval boundary ${amount}`, async ({ page }) => {
      await ready(page);
      const input = page.getByLabel("Message Genie");
      await input.fill("show test big");
      await input.press("Enter");
      await page.getByRole("button", { name: new RegExp(`Add ${id}`) }).click();
      const region = page.getByRole("region", { name: "Order review" });
      await expect(region.getByText(amount, { exact: true }).first()).toBeVisible();
      const next = region.getByRole("button", { name: "Yes, continue" });
      const place = region.getByRole("button", { name: "Yes, place order" });
      if (twice) {
        await expect(place).toHaveCount(0);
        await next.click();
        await expect(region).toContainText("Confirm once more");
        await expect(page.locator(".order")).toHaveCount(0);
      } else {
        await expect(next).toHaveCount(0);
      }
      await place.click();
      await page.getByRole("button", { name: /^Orders\b/ }).click();
      const ordersModal = page.getByRole("dialog", { name: "Recent orders" });
      await expect(ordersModal.locator(".order")).toHaveCount(1);
      await expect(ordersModal.locator(".order")).toContainText(amount);
      await expect(region).toHaveCount(0);
    });
  }
}
