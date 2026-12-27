import { type SubmitEvent, useEffect, useRef, useState } from "react";
import {
  type AccountProfile,
  authenticate,
  clearCart,
  loadProfile,
  logout,
  restoreAccount,
  saveProfile,
} from "./api.ts";
import { ProfileForm } from "./ProfileForm.tsx";
import { Genie } from "../genie/Genie.tsx";

type Mode = "login" | "signup" | "confirm";
const labels = { login: "Sign in", signup: "Create account", confirm: "Confirm email" };
function passwordChecks(value: string) {
  return [
    { label: "At least 5 letters", met: (value.match(/[A-Za-z]/g)?.length ?? 0) >= 5 },
    { label: "At least 2 numbers", met: (value.match(/[0-9]/g)?.length ?? 0) >= 2 },
    { label: "At least 1 symbol (e.g. @, $, &)", met: /[^A-Za-z0-9\s]/.test(value) },
  ];
}
function validPassword(value: string) {
  return (
    new TextEncoder().encode(value).length <= 72 && passwordChecks(value).every((rule) => rule.met)
  );
}
function profileChanged(previous: AccountProfile, next: AccountProfile) {
  const prevAllergens = [...previous.allergens].sort().join(",");
  const nextAllergens = [...next.allergens].sort().join(",");
  return (
    previous.city !== next.city ||
    previous.diet !== next.diet ||
    previous.budget !== next.budget ||
    prevAllergens !== nextAllergens
  );
}
export function AccountPanel() {
  const editor = useRef<HTMLDialogElement>(null);
  const [ready, setReady] = useState(false);
  const [unavailable, setUnavailable] = useState(false);
  const [signedIn, setSignedIn] = useState(false);
  const [profileRevision, setProfileRevision] = useState(0);
  const [editorOpenCount, setEditorOpenCount] = useState(0);
  const [profile, setProfile] = useState<AccountProfile | null>(null);
  const [mode, setMode] = useState<Mode>("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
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

  useEffect(() => {
    function expire() {
      setProfile(null);
      setSignedIn(false);
      setMode("login");
      setMessage("");
      setEmail("");
      setPassword("");
      setShowPassword(false);
      setError("Your session expired. Sign in again.");
    }
    window.addEventListener("twiggy-expired", expire);
    return () => window.removeEventListener("twiggy-expired", expire);
  }, []);

  useEffect(() => {
    if (!profile || message !== "Profile saved.") return;
    const timer = setTimeout(() => setMessage(""), 2600);
    return () => clearTimeout(timer);
  }, [profile, message]);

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
      const normalizedEmail = email.trim();
      let input: Record<string, unknown>;
      if (mode === "confirm") {
        const code = String(data.get("code") ?? "").trim();
        if (!/^[0-9]{6,10}$/.test(code)) {
          throw new Error("Enter the 6–10 digit confirmation code from your email.");
        }
        input = { email: normalizedEmail, code };
      } else if (mode === "signup") {
        const firstName = String(data.get("first_name") ?? "").trim();
        const lastName = String(data.get("last_name") ?? "").trim();
        if (!firstName || !lastName) {
          throw new Error("Enter your first and last name.");
        }
        if (new TextEncoder().encode(password).length > 72) {
          throw new Error("Password must be 72 bytes or fewer.");
        }
        if (!validPassword(password)) {
          throw new Error("Complete all password requirements below.");
        }
        input = {
          email: normalizedEmail,
          password,
          first_name: firstName,
          last_name: lastName,
        };
      } else {
        input = { email: normalizedEmail, password };
      }
      if (!(await authenticate(mode, input))) {
        if (mode === "signup") {
          setEmail(normalizedEmail);
          setPassword("");
          setShowPassword(false);
          setMode("confirm");
          setMessage(
            "If this email can be registered, check it for a confirmation code — or sign in if you already have an account.",
          );
        } else {
          setError(
            mode === "confirm"
              ? "Enter the current confirmation code from your email."
              : "Check your email and password.",
          );
        }
        return;
      }
      setPassword("");
      setShowPassword(false);
      const saved = await loadProfile();
      setProfile(saved);
      setSignedIn(true);
    });
  }

  if (unavailable)
    return (
      <section className="status-card">
        <h2>Can’t load your account</h2>
        <p role="alert" className="status-alert">
          Account service unavailable. Check your connection or server setup and try again.
        </p>
        <button type="button" className="account-primary" onClick={() => setUnavailable(false)}>
          Retry account
        </button>
      </section>
    );
  if (!ready) return <p className="session-loading">Checking your session…</p>;
  const account = (
    <div className={!signedIn ? "welcome" : "profile-wrap"}>
      {!signedIn && (
        <aside className="auth-brand" aria-label="About Twiggy Genie">
          <div className="auth-brand-body">
            <div className="auth-mark" aria-hidden="true">
              <svg
                aria-hidden="true"
                width="20"
                height="20"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.8"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <path d="M4 13h16a8 8 0 0 1-16 0Z" />
                <path d="M12 5v4" />
                <path d="M8 20h8" />
              </svg>
            </div>
            <h2>Order safely with Genie.</h2>
            <p className="auth-lead">
              Natural-language food ordering backed by deterministic diet, allergen, budget, and
              delivery checks.
            </p>
            <ul className="auth-points">
              <li>
                <span className="auth-icon auth-icon-safe" aria-hidden="true">
                  <svg
                    aria-hidden="true"
                    width="15"
                    height="15"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  >
                    <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10Z" />
                    <path d="m9 12 2 2 4-4" />
                  </svg>
                </span>
                <span>Allergen and diet guardrails enforced in code</span>
              </li>
              <li>
                <span className="auth-icon auth-icon-time" aria-hidden="true">
                  <svg
                    aria-hidden="true"
                    width="15"
                    height="15"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  >
                    <circle cx="12" cy="12" r="9" />
                    <path d="M12 7v5l3 2" />
                  </svg>
                </span>
                <span>Live delivery ETA and budget cap on every search</span>
              </li>
              <li>
                <span className="auth-icon auth-icon-check" aria-hidden="true">
                  <svg
                    aria-hidden="true"
                    width="15"
                    height="15"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  >
                    <rect x="4" y="4" width="16" height="16" rx="3" />
                    <path d="m8 12 2.5 2.5L16 9" />
                  </svg>
                </span>
                <span>Two-step confirmation on orders above ₹2,000</span>
              </li>
            </ul>
          </div>
          <p className="auth-meta">6 cities · 120 kitchens · MCP-compatible</p>
        </aside>
      )}
      <section id="delivery" className="auth-card" aria-labelledby="account-heading">
        <div className="account-head">
          <h2 id="account-heading">{signedIn ? "Your profile" : labels[mode]}</h2>
          {profile && (
            <button
              type="button"
              className="account-link"
              onClick={() => editor.current?.close()}
              disabled={busy}
            >
              Close
            </button>
          )}
        </div>
        <p className="hint">
          {signedIn
            ? "Set your delivery details and food preferences."
            : mode === "signup"
              ? "Create your account to get started."
              : mode === "confirm"
                ? "Enter the 6–10 digit code sent to your email."
                : "Welcome back. Your menu and basket are waiting."}
        </p>
        {signedIn ? (
          <>
            <ProfileForm
              key={`${profileRevision}-${editorOpenCount}`}
              profile={profile}
              busy={busy}
              onSave={(input) =>
                void action(async () => {
                  const previous = profile;
                  try {
                    const updated = await saveProfile(input);
                    let notice = "Profile saved.";
                    if (previous && updated && profileChanged(previous, updated)) {
                      try {
                        await clearCart();
                      } catch {
                        notice =
                          "Profile saved, but couldn’t clear your basket. Remove the remaining items in your basket.";
                      }
                    }
                    setProfile(updated);
                    setProfileRevision((v) => v + 1);
                    editor.current?.close();
                    setMessage(notice);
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
                  setPassword("");
                  setShowPassword(false);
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
                {mode === "signup" && (
                  <div className="profile-row">
                    <label>
                      First name
                      <input name="first_name" autoComplete="given-name" maxLength={80} required />
                    </label>
                    <label>
                      Last name
                      <input name="last_name" autoComplete="family-name" maxLength={80} required />
                    </label>
                  </div>
                )}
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
                    <input
                      name="code"
                      inputMode="numeric"
                      maxLength={16}
                      autoComplete="one-time-code"
                      required
                    />
                  </label>
                ) : (
                  <>
                    <label htmlFor="account-password">Password</label>
                    <div className="password-field">
                      <input
                        id="account-password"
                        name="password"
                        type={showPassword ? "text" : "password"}
                        maxLength={72}
                        autoComplete={mode === "signup" ? "new-password" : "current-password"}
                        value={password}
                        onChange={(event) => setPassword(event.target.value)}
                        required
                      />
                      <button
                        type="button"
                        className="password-toggle"
                        aria-label={showPassword ? "Hide password" : "Show password"}
                        aria-pressed={showPassword}
                        onClick={() => setShowPassword((visible) => !visible)}
                      >
                        {showPassword ? (
                          <svg
                            viewBox="0 0 24 24"
                            width="18"
                            height="18"
                            fill="none"
                            stroke="currentColor"
                            strokeWidth="1.9"
                            strokeLinecap="round"
                            strokeLinejoin="round"
                            aria-hidden="true"
                          >
                            <path d="M17.94 17.94A10.94 10.94 0 0 1 12 20C5 20 1 12 1 12a21.8 21.8 0 0 1 5.06-6.94" />
                            <path d="M9.9 4.24A10.94 10.94 0 0 1 12 4c7 0 11 8 11 8a21.8 21.8 0 0 1-2.16 3.19" />
                            <path d="M14.12 14.12a3 3 0 1 1-4.24-4.24" />
                            <path d="M1 1l22 22" />
                          </svg>
                        ) : (
                          <svg
                            viewBox="0 0 24 24"
                            width="18"
                            height="18"
                            fill="none"
                            stroke="currentColor"
                            strokeWidth="1.9"
                            strokeLinecap="round"
                            strokeLinejoin="round"
                            aria-hidden="true"
                          >
                            <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8Z" />
                            <circle cx="12" cy="12" r="3" />
                          </svg>
                        )}
                      </button>
                    </div>
                  </>
                )}
                {mode === "signup" && (
                  <ul className="password-rules" aria-label="Password requirements">
                    {passwordChecks(password).map((rule) => (
                      <li key={rule.label} className={rule.met ? "met" : undefined}>
                        <span aria-hidden="true">{rule.met ? "✓" : "○"}</span>
                        <span>
                          {rule.label}
                          <span className="sr-only">{rule.met ? " — met" : " — not met"}</span>
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
                <button className="account-primary" type="submit">
                  {labels[mode]}
                </button>
              </fieldset>
            </form>
            <div className="auth-switch">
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
                      setPassword("");
                      setShowPassword(false);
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
        {!profile && message && (
          <p aria-live="polite" className="form-note">
            {message}
          </p>
        )}
        {error && (
          <p role="alert" className="form-error">
            {error}
          </p>
        )}
      </section>
    </div>
  );
  if (!profile || !signedIn) return account;
  return (
    <>
      <Genie
        key={profileRevision}
        profile={profile}
        profileNotice={message}
        editProfile={() => {
          setMessage("");
          setError("");
          setEditorOpenCount((n) => n + 1);
          editor.current?.showModal();
        }}
      />
      <dialog
        aria-label="Edit delivery profile"
        ref={editor}
        className="profile-editor"
        onCancel={(e) => {
          if (busy) e.preventDefault();
        }}
      >
        {account}
      </dialog>
    </>
  );
}
