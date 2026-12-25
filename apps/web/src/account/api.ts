import { cartSchema, profileOutput, sessionOutput } from "@twiggy/contracts";

const messages: Record<string, string> = {
  INCORRECT_CREDENTIALS: "Check your email and password.",
  INVALID_SIGNUP:
    "Enter your first and last name, a valid email, and a password matching all requirements.",
  INVALID_LOGIN: "Enter a valid email and password.",
  INVALID_CODE: "Enter the current confirmation code from your email.",
  INVALID_PROFILE: "Check the address, city, diet, allergies and budget.",
  REFRESH_CHAT: "Wait for the current Genie reply to finish, then save your profile.",
  CATALOGUE_UNAVAILABLE: "The city menu is unavailable. Try saving your profile again later.",
  RATE_LIMITED: "Too many requests. Try again in a minute.",
  AUTHENTICATION_REQUIRED: "Your session expired. Sign in again.",
  SESSION_EXPIRED: "Your session expired. Sign in again.",
};

async function api(path: string, method = "GET", body?: unknown) {
  const response = await fetch(path, {
    method,
    cache: "no-store",
    signal: AbortSignal.timeout(7000),
    ...(body === undefined
      ? {}
      : {
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }),
  });
  if (!response.ok) {
    const data: { error?: string } = await response.json().catch(() => ({}));
    throw new Error(messages[data.error ?? ""] ?? "Account service is unavailable. Try again.");
  }
  return response;
}

export async function restoreAccount() {
  const res = await api("/api/auth/session");
  return sessionOutput.parse(await res.json()).authenticated;
}

export async function authenticate(mode: "signup" | "login" | "confirm", input: unknown) {
  const res = await api(`/api/auth/${mode}`, "POST", input);
  return sessionOutput.parse(await res.json()).authenticated;
}

export type AccountProfile = NonNullable<Awaited<ReturnType<typeof readProfile>>>;

async function readProfile(res: Response) {
  const profile = profileOutput.parse(await res.json());
  return (
    profile && {
      ...profile,
      adjusted: res.headers.get("X-Twiggy-Location-Adjusted") === "true",
      distant: res.headers.get("X-Twiggy-Location") === "distant",
    }
  );
}

export async function loadProfile() {
  const res = await api("/api/profile");
  return readProfile(res);
}

export async function saveProfile(input: unknown) {
  const res = await api("/api/profile", "PUT", input);
  return readProfile(res);
}

export async function logout() {
  await api("/api/auth/logout", "POST");
}

function parseCartResponse(body: unknown) {
  if (typeof body !== "object" || body === null || !("cart" in body)) {
    throw new Error("Account service is unavailable. Try again.");
  }
  return cartSchema.parse(body.cart);
}

export async function clearCart() {
  let current = parseCartResponse(await (await api("/api/cart")).json());
  for (const item of current.items) {
    const res = await api("/api/cart", "PATCH", {
      dish_id: item.dish_id,
      operation: "remove",
      expected_version: current.version,
    });
    current = parseCartResponse(await res.json());
  }
}
