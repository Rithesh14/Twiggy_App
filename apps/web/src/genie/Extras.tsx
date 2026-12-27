import { useCallback, useEffect, useRef, useState } from "react";
import { Groups } from "./Groups.tsx";
import "./extras.css";

function Memory({ refresh, search }: { refresh: () => void; search: () => void }) {
  const [enabled, setEnabled] = useState<boolean>();
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");
  const change = useCallback(
    async (action?: string) => {
      setBusy(true);
      setStatus("");
      try {
        const r = await fetch(
          "/api/memory",
          action
            ? {
                method: "PUT",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ action }),
              }
            : { cache: "no-store" },
        );
        if (r.status === 401) window.dispatchEvent(new Event("twiggy-expired"));
        if (r.status === 409) {
          setStatus("Chat is updating. Wait for the reply, then try again.");
          return;
        }
        if (!r.ok) throw new Error("Memory settings unavailable");
        setEnabled((await r.json()).enabled);
        if (action === "disable" || action === "clear") {
          setStatus("Earlier deliveries excluded from suggestions.");
          refresh();
        }
      } catch {
        setStatus("Settings unavailable. Reopen to check your preferences.");
      } finally {
        setBusy(false);
      }
    },
    [refresh],
  );
  useEffect(() => {
    void change();
  }, [change]);
  return (
    <>
      <p>
        Suggest dishes from your five latest delivered orders. Genie checks current prices, hours
        and food restrictions before you choose.
      </p>
      <p>
        Clearing or disabling excludes previous deliveries from future suggestions. Order receipts
        stay available.
      </p>
      {enabled !== undefined && (
        <div className="choices">
          {enabled && (
            <button type="button" className="solid" disabled={busy} onClick={search}>
              Show my usual
            </button>
          )}
          <button
            type="button"
            className="chip"
            disabled={busy}
            onClick={() => change(enabled ? "disable" : "enable")}
          >
            {enabled ? "Disable" : "Enable"} suggestions
          </button>
          <button type="button" className="link" disabled={busy} onClick={() => change("clear")}>
            Clear history
          </button>
        </div>
      )}
      <p aria-live="polite">{status}</p>
    </>
  );
}

export function Extras({
  disabled,
  refresh,
  search,
}: {
  disabled: boolean;
  refresh: () => void;
  search: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [view, setView] = useState<{ title: string; invite?: string }>();
  useEffect(() => {
    function consume() {
      const match = /^#join=([a-zA-Z0-9_-]{43})$/.exec(location.hash);
      if (!match?.[1]) return;
      history.replaceState(history.state, "", location.pathname + location.search);
      setView({ title: "Group order", invite: match[1] });
    }
    consume();
    window.addEventListener("hashchange", consume);
    const expire = () => dialog.current?.close();
    window.addEventListener("twiggy-expired", expire);
    return () => {
      window.removeEventListener("hashchange", consume);
      window.removeEventListener("twiggy-expired", expire);
    };
  }, []);
  useEffect(() => {
    if (view) dialog.current?.showModal();
  }, [view]);
  return (
    <>
      {["My usual", "Group order"].map((title) => (
        <button
          type="button"
          key={title}
          className="link"
          disabled={disabled}
          onClick={() => setView({ title })}
        >
          {title === "My usual" ? (
            <svg
              aria-hidden="true"
              width="14"
              height="14"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.9"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M3 12a9 9 0 1 0 3-6.7L3 8" />
              <path d="M3 3v5h5" />
              <path d="M12 7v5l3 2" />
            </svg>
          ) : (
            <svg
              aria-hidden="true"
              width="14"
              height="14"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.9"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" />
              <circle cx="9" cy="7" r="4" />
              <path d="M22 21v-2a4 4 0 0 0-3-3.87" />
              <path d="M16 3.13a4 4 0 0 1 0 7.75" />
            </svg>
          )}
          <span>{title}</span>
        </button>
      ))}
      <dialog
        className="extras"
        ref={dialog}
        aria-label={view?.title}
        onClose={() => setView(undefined)}
      >
        {view && (
          <>
            <div className="spread">
              <h2>{view.title}</h2>
              <button type="button" className="link" onClick={() => dialog.current?.close()}>
                Close
              </button>
            </div>
            {view.title === "My usual" ? (
              <Memory
                refresh={refresh}
                search={() => {
                  dialog.current?.close();
                  search();
                }}
              />
            ) : (
              <Groups key={view.invite} invite={view.invite} />
            )}
          </>
        )}
      </dialog>
    </>
  );
}
