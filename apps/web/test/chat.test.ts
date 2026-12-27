import { chatSchema } from "@twiggy/contracts";
import { afterEach, expect, test, vi } from "vitest";
import { groupRequest, sameReview } from "../src/genie/groupApi.ts";
import { toHinglish } from "../src/genie/hinglish.ts";
import {
  basketEta,
  buildClaudeCommand,
  timeline,
  sendTurn,
  snapshot,
  updateCart,
  type Chat,
} from "../src/genie/chat.ts";

const state: Chat = {
  search_mode: "local",
  revision: 1,
  cart: {
    version: 0,
    items: [],
    total: 0,
    fees: 0,
    eta_minutes: null,
    can_preview: false,
    blockers: ["EMPTY"],
    effective_constraints: { max_total: 500, diet: "veg", exclude_allergens: [] },
  },
};
const signal = new AbortController().signal;
const final = JSON.stringify({ type: "final", state });
afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});
test("reads blank lines, split unicode and EOF without newline", async () => {
  const updates: unknown[] = [];
  const data = new TextEncoder().encode(`  \r\n{"type":"text","text":"₹"}\n${final}`);
  vi.stubGlobal(
    "fetch",
    async () =>
      new Response(
        new ReadableStream({
          start(controller) {
            for (const byte of data) controller.enqueue(new Uint8Array([byte]));
            controller.close();
          },
        }),
      ),
  );
  await sendTurn(state, "hi", (e) => updates.push(e), signal);
  expect(updates).toEqual([
    { type: "text", text: "₹" },
    { type: "final", state },
  ]);
});
test.each([
  "{}",
  '{"type":"text","text":4}',
  '{"type":"final","state":{}}',
  `${final}\n${final}`,
  "not JSON",
])("rejects malformed streams before rendering a final state (%#)", async (raw) => {
  vi.stubGlobal("fetch", async () => new Response(`${raw}\n`));
  const update = vi.fn();
  await expect(sendTurn(state, "hi", update, signal)).rejects.toThrow(/refresh|connection/i);
  expect(update).not.toHaveBeenCalled();
});
test("invalid cart data fails closed", async () => {
  vi.stubGlobal("fetch", async () =>
    Response.json({ ...state, cart: { ...state.cart, total: "100" } }),
  );
  await expect(snapshot(signal)).rejects.toThrow();
});
test("accepts live and fallback reply provenance fields", () => {
  expect(
    chatSchema.parse({ ...state, search_mode: "google", reply_source: "gemini" }).reply_source,
  ).toBe("gemini");
  const fb = chatSchema.parse({
    ...state,
    search_mode: "google",
    reply_source: "local",
    fallback_reason: "http_429",
  });
  expect(fb.fallback_reason).toBe("http_429");
});
test("read conflicts stop after a bounded number of retries", async () => {
  vi.useFakeTimers();
  const fetcher = vi.fn(async () => new Response(null, { status: 409 }));
  vi.stubGlobal("fetch", fetcher);
  const done = snapshot(signal).then(
    () => false,
    () => true,
  );
  await vi.advanceTimersByTimeAsync(5000);
  expect(fetcher.mock.calls.length).toBeLessThanOrEqual(5);
  expect(await done).toBe(true);
});

test("non-chat revisions do not steal an earlier reply or its activity", () => {
  const event = {
    type: "tool",
    name: "view_cart",
    purpose: "Read",
    status: "finished",
    ms: 1,
    turn_id: crypto.randomUUID(),
    call_id: "a",
  } as const;
  const chat = {
    ...state,
    revision: 7,
    history: ["Legacy", "Done"],
    activity: [[event]],
    reply: "Done",
  };
  expect(timeline(chat).current?.id).toBe(event.turn_id);
  const after = timeline({ ...chat, revision: 9, reply: "History suggestions cleared." });
  expect(after.current).toBeUndefined();
  expect(after.older.map((row) => row.reply)).toEqual(chat.history);
  expect(after.older[0]?.traces).toEqual([]);
  expect(after.older[1]?.traces).toEqual([event]);
});
test.each([
  [404, "ITEM_UNAVAILABLE", "ITEM_UNAVAILABLE"],
  [403, "ITEM_UNAVAILABLE", "ACCESS_LOST"],
  [404, "NOT_FOUND", "ACCESS_LOST"],
] as const)("group error %s %s is classified correctly", async (status, code, expected) => {
  vi.stubGlobal("fetch", async () => Response.json({ ok: false, code }, { status }));
  await expect(groupRequest({})).rejects.toThrow(expected);
});
test("group quote equality ignores field order but catches ETA and eligibility changes", () => {
  const cart = { ...state.cart, eta_minutes: 0 };
  expect(
    sameReview(cart, { ...Object.fromEntries(Object.entries(cart).reverse()) } as typeof cart),
  ).toBe(true);
  expect(sameReview(cart, state.cart)).toBe(false);
  expect(sameReview(cart, { ...cart, can_preview: true })).toBe(false);
});

test("groups also preserve the REST error envelope", async () => {
  vi.stubGlobal("fetch", async () => Response.json({ error: "ITEM_UNAVAILABLE" }, { status: 404 }));
  await expect(groupRequest({})).rejects.toThrow("ITEM_UNAVAILABLE");
});

test("chat cart allows omitted or null max_total when profile has no budget", () => {
  const { max_total: _omitted, ...unlimited } = state.cart.effective_constraints;
  expect(
    chatSchema.safeParse({
      ...state,
      cart: { ...state.cart, effective_constraints: unlimited },
    }).success,
  ).toBe(true);
  expect(
    chatSchema.safeParse({
      ...state,
      cart: { ...state.cart, effective_constraints: { ...unlimited, max_total: null } },
    }).success,
  ).toBe(true);
  expect(
    chatSchema.safeParse({
      ...state,
      cart: { ...state.cart, effective_constraints: { ...unlimited, max_total: -1 } },
    }).success,
  ).toBe(false);
});

test("an expired group session never consumes a response body", async () => {
  const dispatchEvent = vi.fn();
  const json = vi.fn(async () => ({ code: "RECONFIRM_REQUIRED" }));
  vi.stubGlobal("window", { dispatchEvent });
  vi.stubGlobal("fetch", async () => ({ status: 401, ok: false, json }));
  await expect(groupRequest({})).rejects.toThrow("SESSION_EXPIRED");
  expect(dispatchEvent).toHaveBeenCalledOnce();
  expect(json).not.toHaveBeenCalled();
});

test("updateCart calls PATCH /api/cart directly with version and request_id", async () => {
  const fetcher = vi.fn(async (_url: string, _init?: RequestInit) =>
    Response.json({ ok: true, cart: { ...state.cart, version: 2, total: 544 } }),
  );
  vi.stubGlobal("fetch", fetcher);
  const next = await updateCart(1, "D2114", "set", 2);
  expect(next.version).toBe(2);
  expect(next.total).toBe(544);
  const [url, init] = fetcher.mock.calls[0] ?? [];
  expect(url).toBe("/api/cart");
  expect(init?.method).toBe("PATCH");
  const payload = JSON.parse(String(init?.body));
  expect(payload).toMatchObject({
    dish_id: "D2114",
    operation: "set",
    quantity: 2,
    expected_version: 1,
  });
  expect(typeof payload.request_id).toBe("string");
});

test.each([
  [422, { ok: false, code: "BUDGET_EXCEEDED" }, /budget limit/i],
  [409, { ok: false, code: "CART_CHANGED" }, /another tab/i],
  [429, { error: "RATE_LIMITED" }, /too many updates/i],
] as const)("updateCart maps %s error cleanly", async (status, body, expected) => {
  vi.stubGlobal("fetch", async () => Response.json(body, { status }));
  await expect(updateCart(1, "D2114", "set", 2)).rejects.toThrow(expected);
});

test("updateCart fires expiry event on 401 without consuming body", async () => {
  const dispatchEvent = vi.fn();
  const json = vi.fn(async () => ({}));
  vi.stubGlobal("window", { dispatchEvent });
  vi.stubGlobal("fetch", async () => ({ status: 401, ok: false, json }));
  await expect(updateCart(1, "D2114", "remove")).rejects.toThrow(/session expired/i);
  expect(dispatchEvent).toHaveBeenCalledOnce();
  expect(json).not.toHaveBeenCalled();
});

test("buildClaudeCommand builds safe PowerShell and Bash setup commands", () => {
  const ps = buildClaudeCommand(
    { diet: "veg", allergens: ["peanut"], city: "Bengaluru", budget: null },
    "https://rithesh-twiggy-genie-app.up.railway.app/anything",
    "powershell",
  );
  expect(ps).toContain("https://rithesh-twiggy-genie-app.up.railway.app/api/eval/token");
  expect(ps).toContain("https://rithesh-twiggy-genie-app.up.railway.app/mcp");
  expect(ps).toContain('"budget":500');
  expect(ps).toContain("Remove-Variable t");
  const sh = buildClaudeCommand(
    { diet: "jain", allergens: ["dairy", "soy"], city: "O'Brien City", budget: 750 },
    "https://example.test",
    "bash",
  );
  expect(sh).toContain('"budget":750');
  expect(sh).toContain("O'\\''Brien City");
  expect(sh).toContain("unset t");
});

test("toHinglish converts Devanagari hi-IN speech to natural Roman Hinglish", () => {
  expect(toHinglish("डोसा है क्या खाने को")).toBe("dosa hai kya khane ko");
  expect(toHinglish("दो मसाला डोसा दिखाओ")).toBe("do masala dosa dikhao");
  expect(toHinglish("शो मी डोसा अंडर 300")).toBe("show me dosa under 300");
  expect(toHinglish("बिना मूंगफली के पनीर 300 से कम।")).toBe("bina moongfali ke paneer 300 se kam");
  expect(toHinglish("Dosa है क्या खाने को")).toBe("Dosa hai kya khane ko");
  expect(toHinglish("पसंद")).toBe("pasand");
});

test("basket ETA hides unusable estimates when the city changes or kitchen closes", () => {
  const cart = { ...state.cart, eta_minutes: 25000 };
  expect(basketEta({ ...cart, blockers: ["CITY_CONFLICT"] })).toBe("Different city");
  expect(basketEta({ ...cart, blockers: ["RESTAURANT_CLOSED"] })).toBe("Kitchen closed");
  expect(basketEta({ ...cart, blockers: [], eta_minutes: 25 })).toBe("25 min");
});

test("delivery information stays separate from the quoted cart", () => {
  const delivery = { is_open: true, availability: "Open · Closes at 23:00", travel_minutes: 8 };
  const parsed = chatSchema.parse({ ...state, delivery });
  expect(parsed).toHaveProperty("delivery", delivery);
  expect(parsed.cart).toEqual(state.cart);
});
