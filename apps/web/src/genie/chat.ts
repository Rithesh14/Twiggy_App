import {
  cartSchema,
  chatSchema,
  updateSchema,
  type Cart,
  type Chat,
  type Update,
} from "@twiggy/contracts";
export type { Chat, Trace, Order, Cart, Item } from "@twiggy/contracts";

export function basketEta(cart: Cart): string | null {
  if (cart.blockers.includes("CITY_CONFLICT")) return "Different city";
  if (cart.blockers.includes("RESTAURANT_CLOSED")) return "Kitchen closed";
  return cart.eta_minutes === null ? null : `${cart.eta_minutes} min`;
}

export type ShellKind = "powershell" | "bash";

export function buildClaudeCommand(
  profile: { diet: string; allergens: string[]; city: string; budget?: number | null },
  rawOrigin: string,
  shell: ShellKind,
): string {
  const origin = new URL(rawOrigin).origin;
  const payload = JSON.stringify({
    diet: profile.diet,
    allergens: profile.allergens,
    city: profile.city,
    budget: profile.budget ?? 500,
  });
  if (shell === "bash") {
    const q = (v: string) => `'${v.replaceAll("'", "'\\''")}'`;
    return [
      `t=$(curl -fsSL -X POST ${q(`${origin}/api/eval/token`)} -H 'Content-Type: application/json' -d ${q(payload)} | python3 -c "import sys,json; print(json.load(sys.stdin)['token'])")`,
      "claude mcp remove twiggy-genie >/dev/null 2>&1 || true",
      `claude mcp add --transport http twiggy-genie ${q(`${origin}/mcp`)} --header "Authorization: Bearer $t"`,
      "unset t",
    ].join("\n");
  }
  const pq = (v: string) => `'${v.replaceAll("'", "''")}'`;
  return [
    `$t = (Invoke-RestMethod -Method Post -Uri ${pq(`${origin}/api/eval/token`)} -ContentType "application/json" -Body ${pq(payload)}).token`,
    "claude mcp remove twiggy-genie 2>$null",
    `claude mcp add --transport http twiggy-genie ${pq(`${origin}/mcp`)} --header "Authorization: Bearer $t"`,
    "Remove-Variable t",
  ].join("\n");
}

const CART_ERRORS: Record<string, string> = {
  BUDGET_EXCEEDED: "Exceeds your active budget limit.",
  ETA_EXCEEDED: "Exceeds the delivery time limit.",
  ALLERGEN_CONFLICT: "Contains an excluded allergen.",
  DIET_CONFLICT: "Conflicts with your current diet.",
  RESTAURANT_CLOSED: "This kitchen is currently closed.",
  ITEM_UNAVAILABLE: "This item is no longer available.",
  CART_CHANGED: "Basket changed in another tab. Refreshed latest totals.",
  RATE_LIMITED: "Too many updates. Wait a moment and try again.",
  AUTHENTICATION_REQUIRED: "Session expired. Sign in again.",
  PROFILE_REQUIRED: "Save your delivery profile before editing your basket.",
};

export async function updateCart(
  expectedVersion: number,
  dishId: string,
  operation: "set" | "remove",
  quantity?: number,
): Promise<Cart> {
  const response = await fetch("/api/cart", {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    cache: "no-store",
    signal: AbortSignal.timeout(10000),
    body: JSON.stringify({
      dish_id: dishId,
      operation,
      ...(operation === "set" ? { quantity } : {}),
      expected_version: expectedVersion,
      request_id: crypto.randomUUID(),
    }),
  });
  if (response.status === 401) {
    window.dispatchEvent(new Event("twiggy-expired"));
    throw new Error(CART_ERRORS.AUTHENTICATION_REQUIRED);
  }
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const code =
      typeof body === "object" && body !== null && "code" in body && typeof body.code === "string"
        ? body.code
        : typeof body === "object" &&
            body !== null &&
            "error" in body &&
            typeof body.error === "string"
          ? body.error
          : "";
    if (code === "CART_CHANGED") {
      throw Object.assign(new Error(CART_ERRORS.CART_CHANGED), { code });
    }
    throw new Error(CART_ERRORS[code] ?? "Could not update your basket. Please try again.");
  }
  if (typeof body !== "object" || body === null || !("cart" in body)) {
    throw new Error("Could not update your basket. Refresh to check your latest items.");
  }
  return cartSchema.parse(body.cart);
}

export const money = (amount: number) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
  }).format(amount);
export const human = (label: string) => label.replaceAll("_", " ").toLowerCase();

// Settings and lease changes can advance revision without producing a turn.
export function timeline(chat: Chat | null) {
  const history = chat?.history ?? [];
  const rows = history.map((reply, i) => {
    const traces = chat?.activity?.at(i - history.length) ?? [];
    return { reply, traces, id: traces[0]?.turn_id };
  });
  const current = rows.at(-1)?.reply === chat?.reply ? rows.pop() : undefined;
  return { older: rows, current };
}

export async function snapshot(signal: AbortSignal): Promise<Chat> {
  let response: Response;
  for (let attempt = 0; ; attempt++) {
    signal.throwIfAborted();
    response = await fetch("/api/chat", { cache: "no-store", signal });
    if (response.status !== 409 || attempt === 4) break;
    // Only retry reads. A write always requires a new user action.
    await new Promise((resolve) => setTimeout(resolve, 300 * (attempt + 1)));
  }
  if (response.status === 401 && !signal.aborted) window.dispatchEvent(new Event("twiggy-expired"));
  if (!response.ok)
    throw new Error(
      response.status === 401
        ? "Session expired. Sign in again."
        : "Basket unavailable. Please reconnect.",
    );
  return chatSchema.parse(await response.json());
}

export async function sendTurn(
  s: Chat,
  text: string,
  onUpdate: (event: Update) => void,
  signal: AbortSignal,
) {
  const r = await fetch("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    signal,
    body: JSON.stringify({
      text,
      turn_id: crypto.randomUUID(),
      revision: s.revision,
      cart_version: s.cart.version,
      card_id: s.card?.id ?? null,
    }),
  });
  if (r.status === 401 && !signal.aborted) window.dispatchEvent(new Event("twiggy-expired"));
  if (!r.ok || !r.body)
    throw new Error(
      r.status === 409
        ? "Your conversation changed. Refresh and review it again."
        : r.status === 429
          ? "Too many requests. Please wait a minute."
          : r.status === 401
            ? "Session expired. Sign in again."
            : r.status === 400
              ? "Check your message and try again."
              : "The message could not be verified. Refresh to check your basket.",
    );
  const reader = r.body.pipeThrough(new TextDecoderStream("utf-8", { fatal: true })).getReader();
  let buffer = "";
  let final: Extract<Update, { type: "final" }> | undefined;
  const invalid = "Connection interrupted. Refresh to check your basket.";
  function consume(line: string) {
    if (!line.trim()) return;
    if (final || line.length > 262144) throw new Error(invalid);
    let event: Update;
    try {
      event = updateSchema.parse(JSON.parse(line));
    } catch {
      throw new Error(invalid);
    }
    if (event.type === "error")
      throw new Error(
        event.code === "MCP_UNAVAILABLE"
          ? "Order service unavailable. Refresh to check the basket before trying again."
          : event.code === "PROFILE_REQUIRED"
            ? "Save your delivery profile before using chat."
            : "Refresh to see your latest basket.",
      );
    if (event.type === "final") {
      final = event;
      return;
    }
    onUpdate(event);
  }
  try {
    while (true) {
      const chunk = await reader.read();
      if (chunk.done) break;
      buffer += chunk.value;
      const lines = buffer.split("\n");
      buffer = lines.pop() ?? "";
      for (const line of lines) consume(line);
      if (buffer.length > 262144) throw new Error(invalid);
    }
    consume(buffer);
    if (!final) throw new Error(invalid);
    onUpdate(final);
  } finally {
    await reader.cancel().catch(() => {});
  }
}
