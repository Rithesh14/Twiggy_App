import { profileOutput, sessionOutput } from "@twiggy/contracts";

const messages: Record<string, string> = {
  INCORRECT_CREDENTIALS: "Check your email and password.",
  INVALID_SIGNUP: "Enter a valid email and a password of at least 12 characters.",
  INVALID_LOGIN: "Enter a valid email and password.",
  INVALID_PROFILE: "Check the address, coordinates, diet, allergies and budget.",
  INVALID_CODE: "Enter the current confirmation code from your email.",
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

export async function loadProfile() {
  const res = await api("/api/profile");
  return profileOutput.parse(await res.json());
}

export async function saveProfile(input: unknown) {
  const res = await api("/api/profile", "PUT", input);
  return profileOutput.parse(await res.json());
}

export async function logout() {
  await api("/api/auth/logout", "POST");
}
