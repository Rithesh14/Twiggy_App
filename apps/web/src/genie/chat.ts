import { chatSchema, updateSchema, type Chat, type Update } from "@twiggy/contracts";
export type { Chat, Trace, Order, Cart, Item } from "@twiggy/contracts";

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
