import type { Profile } from "@twiggy/contracts";
import { type SubmitEvent, useEffect, useState } from "react";
import { authenticate, loadProfile, logout, restoreAccount, saveProfile } from "./api.ts";
import { ProfileForm } from "./ProfileForm.tsx";
import { Genie } from "../genie/Genie.tsx";

type Mode = "login" | "signup" | "confirm";
const labels = { login: "Sign in", signup: "Create account", confirm: "Confirm email" };
export function AccountPanel() {
  const [ready, setReady] = useState(false);
  const [unavailable, setUnavailable] = useState(false);
  const [signedIn, setSignedIn] = useState(false);
  const [profileRevision, setProfileRevision] = useState(0);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [mode, setMode] = useState<Mode>("login");
  const [email, setEmail] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (unavailable) return;
    let active = true;
    async function initialize() {
      const authenticated = await restoreAccount();
      const saved = authenticated ? await loadProfile() : null;
      if (active) {
        setProfile(saved);
        setSignedIn(authenticated);
        setReady(true);
      }
    }
    initialize().catch(() => {
      if (active) setUnavailable(true);
    });
    return () => {
      active = false;
    };
  }, [unavailable]);

  async function action(fn: () => Promise<void>) {
    setError("");
    setMessage("");
    setBusy(true);
    try {
      await fn();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Account request failed.");
    } finally {
      setBusy(false);
    }
  }

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    void action(async () => {
      const input =
        mode === "confirm"
          ? { email, code: data.get("code") }
          : { email, password: data.get("password") };
      if (!(await authenticate(mode, input))) {
        setMode("confirm");
        setMessage("Check your email for a confirmation code.");
        return;
      }
      setSignedIn(true);
      setProfile(await loadProfile());
    });
  }

  if (unavailable)
    return (
      <section className="mx-auto my-8 max-w-md rounded-3xl bg-white p-7 shadow-sm">
        <h2 className="text-xl font-bold">Can’t load your account</h2>
        <p role="alert" className="my-3">
          Account service unavailable. Check your connection or server setup and try again.
        </p>
        <button type="button" className="account-primary" onClick={() => setUnavailable(false)}>
          Retry account
        </button>
      </section>
    );
  if (!ready) return <p className="my-8 text-center">Checking your session…</p>;
  return (
    <>
      {signedIn && profile && <Genie key={profileRevision} profile={profile} />}
      <section
        id="delivery"
        className="mx-auto my-8 w-full max-w-md rounded-3xl bg-white p-7 shadow-sm sm:p-10"
        aria-labelledby="account-heading"
      >
        <h2 id="account-heading" className="text-2xl font-bold">
          {signedIn ? "Your profile" : labels[mode]}
        </h2>
        {signedIn ? (
          <>
            <ProfileForm
              profile={profile}
              busy={busy}
              onSave={(input) =>
                void action(async () => {
                  try {
                    setProfile(await saveProfile(input));
                    setProfileRevision((v) => v + 1);
                    setMessage("Profile saved.");
                  } catch (failure) {
                    if (!(await restoreAccount())) {
                      setSignedIn(false);
                      setProfile(null);
                      setMode("login");
                    }
                    throw failure;
                  }
                })
              }
            />
            <button
              className="account-link"
              type="button"
              disabled={busy}
              onClick={() =>
                void action(async () => {
                  await logout();
                  setProfile(null);
                  setSignedIn(false);
                  setMode("login");
                  setEmail("");
                })
              }
            >
              Sign out
            </button>
          </>
        ) : (
          <>
            <form key={mode} className="account-form" onSubmit={submit}>
              <fieldset disabled={busy}>
                <legend className="sr-only">{labels[mode]}</legend>
                <label>
                  Email
                  <input
                    type="email"
                    name="email"
                    required
                    autoComplete="username"
                    value={email}
                    onChange={(event) => setEmail(event.target.value)}
                  />
                </label>
                {mode === "confirm" ? (
                  <label>
                    Confirmation code
                    <input name="code" inputMode="numeric" autoComplete="one-time-code" required />
                  </label>
                ) : (
                  <label>
                    Password
                    <input
                      name="password"
                      type="password"
                      minLength={mode === "signup" ? 12 : undefined}
                      maxLength={72}
                      autoComplete={mode === "signup" ? "new-password" : "current-password"}
                      required
                    />
                  </label>
                )}
                <button className="account-primary" type="submit">
                  {labels[mode]}
                </button>
              </fieldset>
            </form>
            <div className="flex flex-wrap gap-4">
              {(["login", "signup", "confirm"] as const)
                .filter((option) => option !== mode)
                .map((option) => (
                  <button
                    key={option}
                    className="account-link"
                    type="button"
                    disabled={busy}
                    onClick={() => {
                      setMode(option);
                      setMessage("");
                      setError("");
                    }}
                  >
                    {labels[option]}
                  </button>
                ))}
            </div>
          </>
        )}
        {message && (
          <p aria-live="polite" className="mt-4 text-sm">
            {message}
          </p>
        )}
        {error && (
          <p role="alert" className="mt-4 text-sm text-red-800">
            {error}
          </p>
        )}
      </section>
    </>
  );
}
