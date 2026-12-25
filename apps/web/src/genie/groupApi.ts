import type { Cart } from "./chat.ts";

export type Payload = Record<string, unknown>;

export async function groupRequest<T>(data: Payload, path = "groups"): Promise<T> {
  const response = await fetch(`/api/${path}`, {
    method: path === "cart" ? "PATCH" : "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
    signal: AbortSignal.timeout(15000),
  });
  if (response.status === 401) {
    window.dispatchEvent(new Event("twiggy-expired"));
    throw new Error("SESSION_EXPIRED");
  }
  if (response.status === 403) throw new Error("ACCESS_LOST");
  const result = await response.json().catch(() => null);
  if (response.status === 404)
    throw new Error(
      (result?.code ?? result?.error) === "ITEM_UNAVAILABLE" ? "ITEM_UNAVAILABLE" : "ACCESS_LOST",
    );
  if (!result) throw new Error("UNAVAILABLE");
  if ((!response.ok || result.ok === false) && result.code !== "RECONFIRM_REQUIRED") {
    throw new Error(typeof result.code === "string" ? result.code : result.error || "UNAVAILABLE");
  }
  return result;
}

// Compare all review fields, independent of JSON object key order. The server
// still validates its own bound quote immediately before committing an order.
function sameFields(a: unknown, b: unknown): boolean {
  if (a === b) return true;
  if (
    typeof a !== "object" ||
    typeof b !== "object" ||
    !a ||
    !b ||
    Array.isArray(a) !== Array.isArray(b)
  )
    return false;
  return (
    Object.keys(a).length === Object.keys(b).length &&
    Object.entries(a).every(
      ([key, value]) => Object.hasOwn(b, key) && sameFields(value, (b as Payload)[key]),
    )
  );
}
export const sameReview = (a: Cart, b: Cart) => sameFields(a, b);
