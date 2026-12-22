export type Item = { dish_id: string; name: string; quantity: number; line_total: number };
export type Cart = {
  version: number;
  items: Item[];
  total: number;
  fees: number;
  eta_minutes: number | null;
  can_preview: boolean;
  blockers: string[];
  effective_constraints: {
    max_total: number;
    diet: string;
    exclude_allergens: string[];
    max_eta_minutes?: number;
  };
};
export type Order = { order_id: string; status: string; total: number };
export type Trace = {
  type: "tool";
  name: string;
  purpose: string;
  ms: number;
  count?: number;
  status: string;
  turn_id: string;
};
export type Chat = {
  search_mode: "google" | "local";
  revision: number;
  cursor?: number;
  reply?: string;
  history?: string[];
  cart: Cart;
  options?: {
    dish_id: string;
    name: string;
    price: number;
    eta_minutes: number;
    spice_level: number;
    restaurant?: string;
    veg_type: string;
    allergens: string[];
  }[];
  has_more?: boolean;
  card?: {
    id: string;
    version: number;
    expires_at: string;
    stage: number;
    high: boolean;
    destination: string;
  } | null;
  recent?: string[];
  orders?: Record<string, Order>;
};
type Update =
  | Trace
  | { type: "text"; text: string }
  | { type: "final"; state: Chat }
  | { type: "error"; code: string };

export const money = (amount: number) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
  }).format(amount);
export const human = (label: string) => label.replaceAll("_", " ").toLowerCase();

export async function snapshot(signal: AbortSignal): Promise<Chat> {
  const response = await fetch("/api/chat", { cache: "no-store", signal });
  if (response.status === 409 && !signal.aborted) {
    // Only retry reads. A write always requires a new user action.
    await new Promise((resolve) => setTimeout(resolve, 300));
    return snapshot(signal);
  }
  if (!response.ok)
    throw new Error(
      response.status === 401
        ? "Session expired. Sign in again."
        : "Basket unavailable. Please reconnect.",
    );
  return response.json();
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
  if (!r.ok || !r.body)
    throw new Error(
      r.status === 409
        ? "Your conversation changed. Refresh and review it again."
        : r.status === 429
          ? "Too many requests. Please wait a minute."
          : "The message could not be sent.",
    );
  const reader = r.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  let finished = false;
  while (true) {
    const chunk = await reader.read();
    if (chunk.done) break;
    buffer += chunk.value;
    const lines = buffer.split("\n");
    buffer = lines.pop() ?? "";
    for (const line of lines) {
      const event: Update = JSON.parse(line);
      if (event.type === "error")
        throw new Error(
          event.code === "MCP_UNAVAILABLE"
            ? "Order service unavailable. Refresh to check the basket before trying again."
            : "Refresh to see your latest basket.",
        );
      if (event.type === "final") finished = true;
      onUpdate(event);
    }
  }
  if (!finished) throw new Error("Connection lost. Check your basket before trying again.");
}
