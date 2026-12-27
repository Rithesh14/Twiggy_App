import { healthSchema } from "@twiggy/contracts";
import { useEffect, useState } from "react";
import { AccountPanel } from "./account/AccountPanel.tsx";

type Status = "Checking API…" | "API online" | "API unavailable";

async function checkHealth(signal: AbortSignal): Promise<Status> {
  try {
    const response = await fetch("/healthz", {
      cache: "no-store",
      signal: AbortSignal.any([signal, AbortSignal.timeout(5000)]),
    });
    if (response.ok && healthSchema.safeParse(await response.json()).success) {
      return "API online";
    }
  } catch {
    // Timeouts, network errors and malformed responses all mean liveness is unverified.
  }
  return "API unavailable";
}

export function App() {
  const [status, setStatus] = useState<Status>("Checking API…");
  const checking = status === "Checking API…";

  useEffect(() => {
    if (!checking) return;
    const controller = new AbortController();
    checkHealth(controller.signal).then((next) => {
      if (!controller.signal.aborted) setStatus(next);
    });
    return () => controller.abort();
  }, [checking]);

  const dotClass = checking
    ? "dot dot-warn"
    : status === "API online"
      ? "dot dot-ok"
      : "dot dot-err";

  return (
    <div className="shell">
      <header className="masthead">
        <div className="masthead-inner">
          <div className="brand">
            <span className="brand-mark" aria-hidden="true">
              <svg
                aria-hidden="true"
                width="16"
                height="16"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <path d="M4 13h16a8 8 0 0 1-16 0Z" />
                <path d="M12 5v4" />
                <path d="M8 20h8" />
              </svg>
            </span>
            <h1>Twiggy Genie</h1>
            <span className="masthead-sep" aria-hidden="true" />
            <p className="demo-note">Simulation · No real payments or deliveries</p>
          </div>
          <div className="health">
            <p role="status" className="health-status">
              <span className={dotClass} aria-hidden="true" />
              {status}
            </p>
            <button
              type="button"
              className="ghost-btn"
              onClick={() => setStatus("Checking API…")}
              disabled={checking}
            >
              Check again
            </button>
          </div>
        </div>
      </header>
      <main className="app">
        <AccountPanel />
      </main>
    </div>
  );
}
