import type { Profile } from "@twiggy/contracts";
import { useCallback, useEffect, useRef, useState } from "react";
import { Basket } from "./Basket.tsx";
import { type Chat, type Trace, human, money, sendTurn, snapshot } from "./chat.ts";
import "./genie.css";
import { Extras } from "./Extras.tsx";
import { Voice } from "./Voice.tsx";

const examples = ["Show spicy veg food", "Find dishes under ₹300", "Show mild options"];
export function Genie({ profile }: { profile: Profile }) {
  const [chat, setChat] = useState<Chat | null>(null);
  const composer = useRef<HTMLInputElement>(null);
  const [speechLanguage, setSpeechLanguage] = useState("en-IN");
  const [draft, setDraft] = useState("");
  const [traces, setTraces] = useState<Trace[]>([]);
  const [error, setError] = useState("");
  const [active, setActive] = useState(false);
  const [answer, setAnswer] = useState("");
  const [message, setMessage] = useState("");
  const revision = useRef(0);
  const draftRevision = useRef<number | undefined>(undefined);
  const [expired, setExpired] = useState(false);
  const [connected, setConnected] = useState(false);
  const busy = useRef(false);
  const sheet = useRef<HTMLDialogElement>(null);
  const dialogue = useRef<HTMLDivElement>(null);
  const inflight = useRef<AbortController | null>(null);
  const sync = useRef<(restart?: boolean | "reload") => void>(() => {});

  useEffect(() => {
    window.scrollTo({ top: 0 });
    const controller = new AbortController();
    let source: EventSource | undefined;
    let cursor = 0;
    let sequence = 0;
    let deferred = false;
    let pending: ReturnType<typeof setTimeout> | undefined;
    async function load() {
      if (busy.current) {
        deferred = true;
        return;
      }
      const request = ++sequence;
      deferred = false;
      try {
        const next = await snapshot(
          AbortSignal.any([controller.signal, AbortSignal.timeout(15000)]),
        );
        if (controller.signal.aborted || request !== sequence) return;
        if (busy.current) {
          deferred = true;
          return;
        }
        if (next.revision < revision.current) return;
        if (next.revision !== revision.current) {
          setMessage("");
          setTraces([]);
          revision.current = next.revision;
        }
        if (draftRevision.current !== next.revision) setDraft("");
        setChat(next);
        if (source) return;
        cursor = next.cursor ?? 0;
        source = new EventSource(`/api/events?after=${cursor}&groups=1`);
        source.onopen = () => setConnected(true);
        source.onerror = () => setConnected(false);
        source.addEventListener("groups", () => window.dispatchEvent(new Event("twiggy-groups")));
        source.addEventListener("expired", () => {
          window.dispatchEvent(new Event("twiggy-expired"));
          source?.close();
          setConnected(false);
          setChat(null);
          setError("Session expired. Sign in again.");
        });
        source.onmessage = (e) => {
          const id = Number(e.lastEventId);
          if (id <= cursor) return;
          cursor = id;
          // A single checkout can commit several changes in the same event batch.
          if (pending === undefined) {
            pending = setTimeout(() => {
              pending = undefined;
              void load();
            }, 60);
          }
        };
      } catch {
        if (!controller.signal.aborted && request === sequence) {
          setError("Unable to refresh your basket. Reconnect before ordering.");
          setChat(null);
        }
      }
    }
    sync.current = (restart) => {
      if (restart === true) {
        source?.close();
        source = undefined;
        setConnected(false);
      }
      if (restart || deferred) void load();
    };
    void load();
    return () => {
      clearTimeout(pending);
      controller.abort();
      source?.close();
      inflight.current?.abort();
    };
  }, []);

  useEffect(() => {
    setExpired(false);
    if (!chat?.card) return;
    const timer = setTimeout(
      () => setExpired(true),
      Math.max(0, Date.parse(chat.card.expires_at) - Date.now()),
    );
    return () => clearTimeout(timer);
  }, [chat?.card]);

  useEffect(() => {
    const panel = dialogue.current;
    if (panel && (active || chat?.reply)) panel.scrollTop = panel.scrollHeight;
  }, [active, chat?.reply]);

  const send = async (text: string) => {
    if (!chat || busy.current || !text.trim() || error) return;
    busy.current = true;
    const abort = new AbortController();
    inflight.current = abort;
    sheet.current?.close();
    setActive(true);
    setMessage(text);
    setDraft("");
    setAnswer("");
    setTraces([]);
    try {
      await sendTurn(
        chat,
        text.trim(),
        (event) => {
          if (event.type === "tool") {
            setTraces((prev) => [
              ...prev.filter((t) => t.status !== "pending" || t.name !== event.name),
              event,
            ]);
          }
          if (event.type === "text") setAnswer((v) => v + event.text);
          if (event.type === "final") {
            revision.current = event.state.revision;
            setChat(event.state);
          }
        },
        AbortSignal.any([abort.signal, AbortSignal.timeout(40000)]),
      );
    } catch (e) {
      if (!abort.signal.aborted) setError(e instanceof Error ? e.message : "Refresh your basket.");
    } finally {
      busy.current = false;
      setActive(false);
      sync.current();
    }
  };

  const refresh = useCallback(() => sync.current("reload"), []);
  const cart = chat?.cart;
  const card = !active && !expired && !error && chat?.card;
  const disabled = active || !!error;
  const basket = cart && <Basket cart={cart} send={send} hasCard={!!card} disabled={disabled} />;
  const orders = (chat?.recent ?? []).flatMap((id) => chat?.orders?.[id] ?? []);
  return (
    <section className="genie" aria-label="Genie ordering">
      <header className="prefs spread">
        <div className="choices">
          <span className="location">⌖ {profile.city}</span>
          {chat?.search_mode === "local" && <small>Local search</small>}
          {chat?.search_mode === "google" && (
            <small>
              Google-assisted search · Search phrases may be sent to Google. Leave out personal
              details.
            </small>
          )}
          <span className="pill">{cart?.effective_constraints.diet ?? profile.diet}</span>
          {(cart?.effective_constraints.exclude_allergens ?? profile.allergens).map((label) => (
            <span key={label} className="pill">
              No {human(label)}
            </span>
          ))}
        </div>
        <div className="choices actions">
          <Extras disabled={!chat || disabled} refresh={refresh} search={() => send("my usual")} />
          <a href="#delivery">Edit profile</a>
        </div>
      </header>
      <div className="workspace">
        <section className="chat surface" aria-label="Conversation">
          <div className="spread channel">
            <div className="choices">
              <span className="avatar" aria-hidden="true">
                ✦
              </span>
              <h2>Chat with Genie</h2>
            </div>
            <small>{connected ? "Live updates" : "Connecting…"}</small>
          </div>
          <div className="dialogue" ref={dialogue}>
            {!chat?.history?.length && !active && (
              <div className="intro">
                <span className="eyebrow">YOUR FOOD ASSISTANT</span>
                <h3>
                  What are you
                  <br />
                  craving today<span>?</span>
                </h3>
                <p>
                  Tell me a dish, a budget or a delivery time. I’ll check what fits your
                  preferences.
                </p>
                <div className="choices">
                  {examples.map((t) => (
                    <button
                      type="button"
                      className="chip"
                      key={t}
                      disabled={!chat || disabled}
                      onClick={() => send(t)}
                    >
                      {t}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {chat?.history?.slice(0, active ? undefined : -1).map((line, index, list) => (
              <p className="older" key={list.slice(0, index + 1).join("|")}>
                {line}
              </p>
            ))}
            {message && <p className="sent">{message}</p>}
            {traces.length > 0 && (
              <details className="trace" open={active}>
                <summary>
                  {active ? "Checking" : "View"} tool activity · {traces.length}
                </summary>
                {traces.map((t, index) => (
                  <div
                    key={traces
                      .slice(0, index + 1)
                      .map((step) => step.name)
                      .join("|")}
                    className="spread"
                  >
                    <span>
                      {t.purpose}
                      <code>{t.name}</code>
                    </span>
                    <small>
                      {t.count === undefined
                        ? t.status
                        : `${t.count} ${t.count === 1 ? "match" : "matches"}`}{" "}
                      · {t.ms} ms
                    </small>
                  </div>
                ))}
              </details>
            )}
            <div aria-live="polite" aria-atomic="true">
              {(chat?.reply || active) && (
                <p className="reply">{active ? answer || "Checking your basket…" : chat?.reply}</p>
              )}
            </div>
            {!active && (
              <div className="offers">
                {chat?.options?.map((d) => (
                  <article className="offer" key={d.dish_id}>
                    <div className="spread">
                      <small>{d.restaurant ?? "Same kitchen"}</small>
                      <b>{money(d.price)}</b>
                    </div>
                    <h4>{d.name}</h4>
                    <p>
                      {d.veg_type} · Spice {d.spice_level}/5 · {d.eta_minutes} min
                    </p>
                    <p>
                      {d.allergens.length
                        ? `Contains ${d.allergens.map(human).join(", ")}`
                        : "No listed allergens"}
                    </p>
                    <button
                      className="chip"
                      type="button"
                      disabled={disabled}
                      onClick={() => send(`add ${d.dish_id}`)}
                    >
                      Add {d.dish_id} +
                    </button>
                  </article>
                ))}
              </div>
            )}
            {chat?.has_more && (
              <button
                type="button"
                className="link"
                disabled={disabled}
                onClick={() => send("more options")}
              >
                Show more
              </button>
            )}
            {expired && (
              <p className="warn">This review expired. Request another before ordering.</p>
            )}
            {card && cart && (
              <section className="review" aria-label="Order review" key={card.id}>
                <div className="spread">
                  <h3>{card.stage === 2 ? "Confirm once more" : "Review your order"}</h3>
                  <small>Until {new Date(card.expires_at).toLocaleTimeString()}</small>
                </div>
                {cart.items.map((d) => (
                  <div key={d.dish_id} className="spread">
                    <span>
                      {d.quantity} × {d.name}
                    </span>
                    <span>{money(d.line_total)}</span>
                  </div>
                ))}
                <div className="spread">
                  <span>Fees</span>
                  <span>{money(cart.fees)}</span>
                </div>
                <div className="spread total">
                  <strong>Payable</strong>
                  <strong>{money(cart.total)}</strong>
                </div>
                <p>
                  {card.destination} · {cart.eta_minutes} min
                </p>
                {card.high && (
                  <p className="warn">
                    {card.stage === 1
                      ? "Above ₹2,000. Two separate approvals required."
                      : "Above ₹2,000. Your first approval did not place an order."}
                  </p>
                )}
                <div className="choices">
                  <button
                    type="button"
                    className="solid"
                    disabled={!connected || !!draft.trim()}
                    onClick={() => send("yes")}
                  >
                    {card.high && card.stage === 1 ? "Yes, continue" : "Yes, place order"}
                  </button>
                  <button type="button" className="chip" onClick={() => send("edit")}>
                    Edit
                  </button>
                  <button type="button" className="chip" onClick={() => send("no")}>
                    No
                  </button>
                </div>
              </section>
            )}
            {orders.map((o) => (
              <article className="order" key={o.order_id}>
                <div className="spread">
                  <b>Order · {o.order_id.slice(0, 8)}</b>
                  <strong>{money(o.total)}</strong>
                </div>
                <p aria-live="polite">{human(o.status)}</p>
                <div className="choices">
                  <button
                    className="link"
                    type="button"
                    disabled={disabled}
                    onClick={() => send(`track ${o.order_id}`)}
                  >
                    Track order
                  </button>
                  {["PLACED", "ACCEPTED"].includes(o.status) && (
                    <button
                      className="link"
                      type="button"
                      disabled={disabled}
                      onClick={() => send(`cancel ${o.order_id}`)}
                    >
                      Cancel order
                    </button>
                  )}
                </div>
              </article>
            ))}
            {error && (
              <div role="alert" className="warn">
                {error}{" "}
                <button
                  className="link"
                  type="button"
                  onClick={() => {
                    setError("");
                    setChat(null);
                    sync.current(true);
                  }}
                >
                  Refresh
                </button>
              </div>
            )}
          </div>
          <Voice
            key={chat?.revision}
            language={speechLanguage}
            onLanguage={setSpeechLanguage}
            disabled={!chat || disabled || !!draft}
            onDraft={(text) => {
              draftRevision.current = chat?.revision;
              setDraft(text);
              composer.current?.focus();
            }}
            review={
              card && cart
                ? `${cart.items.map((item) => `${item.quantity} times ${item.name}`).join(", ")}. Total ${cart.total} rupees. Estimated delivery ${cart.eta_minutes} minutes. Do you confirm?`
                : ""
            }
          />
          <form
            className="composer"
            onSubmit={(e) => {
              e.preventDefault();
              void send(draft);
            }}
          >
            <input
              ref={composer}
              value={draft}
              aria-label="Message Genie"
              maxLength={500}
              placeholder="Ask for a dish or edit…"
              disabled={!chat || disabled}
              onChange={(e) => {
                draftRevision.current = chat?.revision;
                setDraft(e.target.value);
              }}
            />
            <button
              type="submit"
              disabled={!chat || disabled || !draft.trim()}
              className="solid"
              aria-label="Send message"
            >
              ↑
            </button>
          </form>
        </section>
        <aside aria-label="Live basket" className="basket surface">
          {basket ?? "Loading basket…"}
        </aside>
      </div>
      {cart && (
        <>
          <span className="sr-only" aria-live="polite">
            Basket updated. {cart.items.length} lines, {money(cart.total)}.
          </span>
          <button
            type="button"
            className="basket-toggle"
            onClick={() => sheet.current?.showModal()}
          >
            Open basket · {cart.items.reduce((n, l) => n + l.quantity, 0)}{" "}
            <b>
              {money(cart.total)} {cart.eta_minutes ? ` · ${cart.eta_minutes} min` : ""}
            </b>
          </button>
          <dialog ref={sheet} aria-label="Your basket">
            <button className="link close" type="button" onClick={() => sheet.current?.close()}>
              Close
            </button>
            {basket}
          </dialog>
        </>
      )}
    </section>
  );
}
