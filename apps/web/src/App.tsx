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

  const dot = checking ? "bg-amber-500" : status === "API online" ? "bg-emerald-600" : "bg-red-600";

  return (
    <main className="app">
      <header className="masthead">
        <svg aria-hidden="true" viewBox="0 0 76 64" width="46">
          <path d="M5 31h66a33 27 0 0 1-66 0" fill="#ef6735" />
          <path
            d="M7 32h62M28 58h20M24 21c-7-7 7-10 0-17M38 21c-7-7 7-10 0-17"
            fill="none"
            stroke="currentColor"
            strokeWidth="4"
            strokeLinecap="round"
          />
          <path d="M58 2q1 10 11 11-10 1-11 11-1-10-11-11Q57 12 58 2" fill="#ef6735" />
        </svg>
        <h1>Twiggy Genie</h1>
        <div className="health">
          <p role="status" className="flex items-center gap-2 font-semibold">
            <span className={`size-2.5 rounded-full ${dot}`} />
            {status}
          </p>
          <button
            type="button"
            className="account-link"
            onClick={() => setStatus("Checking API…")}
            disabled={checking}
          >
            Check again
          </button>
        </div>
      </header>
      <p className="mt-3 text-center text-sm text-[#45665d]">
        Food ordering simulation · No real payments or deliveries
      </p>
      <AccountPanel />
    </main>
  );
}
