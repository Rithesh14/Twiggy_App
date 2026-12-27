import { DeliveryDetails } from "./DeliveryDetails.tsx";
import type { AccountProfile } from "../account/api.ts";
import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import { Basket } from "./Basket.tsx";
import {
  type Chat,
  type Trace,
  human,
  money,
  sendTurn,
  snapshot,
  timeline,
  updateCart,
} from "./chat.ts";
import "./genie.css";
import { ClaudeCode } from "./ClaudeCode.tsx";
import { OrderEstimate } from "./OrderEstimate.tsx";
import { Extras } from "./Extras.tsx";
import { type OrbState, SignalOrb } from "./SignalOrb.tsx";
import { VoiceButton, VoiceMeta, VoiceStatus, useVoice } from "./Voice.tsx";

function StatusMark({ status }: { status: Trace["status"] }) {
  if (status === "pending") {
    return (
      <svg
        className="status-mark status-pending"
        viewBox="0 0 16 16"
        width="13"
        height="13"
        aria-hidden="true"
      >
        <circle cx="8" cy="8" r="5.5" fill="none" stroke="currentColor" strokeWidth="1.6" />
        <path
          d="M8 2.5a5.5 5.5 0 0 1 5.5 5.5"
          fill="none"
          stroke="var(--accent)"
          strokeWidth="1.8"
          strokeLinecap="round"
        />
      </svg>
    );
  }
  if (status === "finished") {
    return (
      <svg
        className="status-mark status-ok"
        viewBox="0 0 16 16"
        width="13"
        height="13"
        aria-hidden="true"
      >
        <circle cx="8" cy="8" r="6" fill="var(--ok-bg)" stroke="var(--ok-border)" strokeWidth="1" />
        <path
          className="status-check"
          d="M5.2 8.2 7.2 10.2 11 6"
          fill="none"
          stroke="var(--ok-ink)"
          strokeWidth="1.7"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    );
  }
  if (status === "second approval needed") {
    return (
      <svg
        className="status-mark status-warn"
        viewBox="0 0 16 16"
        width="13"
        height="13"
        aria-hidden="true"
      >
        <circle
          cx="8"
          cy="8"
          r="6"
          fill="var(--warn-bg)"
          stroke="var(--warn-border)"
          strokeWidth="1"
        />
        <path
          d="M8 4.8v4M8 11.2v.1"
          fill="none"
          stroke="var(--warn-ink)"
          strokeWidth="1.7"
          strokeLinecap="round"
        />
      </svg>
    );
  }
  return (
    <svg
      className="status-mark status-err"
      viewBox="0 0 16 16"
      width="13"
      height="13"
      aria-hidden="true"
    >
      <circle
        cx="8"
        cy="8"
        r="6"
        fill="var(--accent-soft)"
        stroke="var(--accent-border)"
        strokeWidth="1"
      />
      <path
        d="M5.6 5.6 10.4 10.4M10.4 5.6 5.6 10.4"
        fill="none"
        stroke="var(--accent)"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
    </svg>
  );
}

function Activity({
  traces,
  active = false,
  past = false,
}: {
  traces: Trace[];
  active?: boolean;
  past?: boolean;
}) {
  if (!traces.length) return null;
  const cls = past ? "past-activity" : active ? "trace is-thinking" : "trace";
  return (
    <details className={cls} open={active}>
      <summary>
        {active ? "Checking" : "View"} MCP activity · {traces.length}
      </summary>
      {traces.map((t) => (
        <div key={t.call_id} className="spread">
          <span className="trace-label">
            <StatusMark status={t.status} />
            <span>
              {t.purpose}
              <code>{t.name}</code>
            </span>
          </span>
          <small>
            {t.count === undefined ? t.status : `${t.count} ${t.count === 1 ? "match" : "matches"}`}{" "}
            · {t.ms} ms
          </small>
        </div>
      ))}
    </details>
  );
}

function modeBadge(chat: Chat | null) {
  if (!chat) return null;
  if (chat.search_mode === "local") {
    return { label: "Local mode", tone: "mode-local" };
  }
  if (chat.reply_source === "gemini") {
    return { label: "Gemini live", tone: "mode-live" };
  }
  if (chat.reply_source === "local" && chat.fallback_reason) {
    const why =
      chat.fallback_reason === "http_429"
        ? "rate limit"
        : chat.fallback_reason === "http_503"
          ? "busy"
          : chat.fallback_reason === "timeout_or_network"
            ? "timeout"
            : "offline";
    return { label: `Local fallback · ${why}`, tone: "mode-fallback" };
  }
  return { label: "Gemini ready", tone: "mode-live" };
}

const ORDER_STEPS = [
  { status: "PLACED", label: "Placed" },
  { status: "ACCEPTED", label: "Accepted" },
  { status: "PREPARING", label: "Preparing" },
  { status: "OUT_FOR_DELIVERY", label: "On the way" },
  { status: "DELIVERED", label: "Delivered" },
] as const;

function DietMark({ type }: { type: string }) {
  const kind =
    type === "nonveg" ? "nonveg" : type === "egg" || type === "eggetarian" ? "egg" : "veg";
  return (
    <span className={`diet-mark diet-${kind}`} aria-hidden="true">
      <span />
    </span>
  );
}

function SpiceMeter({ level }: { level: number }) {
  const filled = Math.max(0, Math.min(5, Math.round(level)));
  return (
    <span className="spice-meter" aria-hidden="true">
      {[1, 2, 3, 4, 5].map((n) => (
        <span key={n} className={n <= filled ? "spice-pip spice-on" : "spice-pip"} />
      ))}
    </span>
  );
}

function OrderTrack({ status }: { status: string }) {
  if (status === "CANCELLED") return null;
  const idx = ORDER_STEPS.findIndex((step) => step.status === status);
  if (idx < 0) return null;
  return (
    <div className="order-progress" aria-hidden="true">
      <div className="order-track">
        {ORDER_STEPS.map((step, i) => (
          <span key={step.status} className={i <= idx ? "track-seg track-on" : "track-seg"} />
        ))}
      </div>
      <div className="order-step-labels">
        {ORDER_STEPS.map((step, i) => (
          <span
            key={step.status}
            className={i === idx ? "step-current" : i < idx ? "step-done" : ""}
          >
            {step.label}
          </span>
        ))}
      </div>
    </div>
  );
}

const examples = ["Show spicy veg food", "Find dishes under ₹300", "Show mild options"];
export function Genie({
  profile,
  editProfile,
  profileNotice,
}: {
  profile: AccountProfile;
  editProfile: () => void;
  profileNotice: string;
}) {
  const [chat, setChat] = useState<Chat | null>(null);
  const composer = useRef<HTMLInputElement>(null);
  const [speechLanguage, setSpeechLanguage] = useState("hinglish");
  const [draft, setDraft] = useState("");
  const [traces, setTraces] = useState<Trace[]>([]);
  const [syncError, setSyncError] = useState(false);
  const [error, setError] = useState("");
  const [cartBusy, setCartBusy] = useState(false);
  const [cartError, setCartError] = useState("");
  const [active, setActive] = useState(false);
  const [answer, setAnswer] = useState("");
  const [message, setMessage] = useState("");
  // Keep typed messages in this tab only. Never persist them in browser storage.
  const [previous, setPrevious] = useState<{ id: string; message: string }[]>([]);
  const latest = useRef<HTMLDivElement>(null);
  const revision = useRef(0);
  const draftRevision = useRef<number | undefined>(undefined);
  const draftCartVersion = useRef<number | undefined>(undefined);
  const [expired, setExpired] = useState(false);
  const [connected, setConnected] = useState(false);
  const busy = useRef(false);
  const sheet = useRef<HTMLDialogElement>(null);
  const [ordersOpen, setOrdersOpen] = useState(false);
  const ordersDialog = useRef<HTMLDialogElement>(null);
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
          // A memory or lease update can leave the most recent actual turn intact.
          const lastId = next.activity?.at(-1)?.[0]?.turn_id;
          setPrevious((rows) => (lastId && rows.at(-1)?.id === lastId ? rows : []));
          setMessage("");
          setTraces([]);
          revision.current = next.revision;
        }
        if (
          draftRevision.current !== next.revision ||
          draftCartVersion.current !== next.cart.version
        ) {
          setDraft("");
        }
        setSyncError(false);
        setChat(next);
        if (source) return;
        cursor = next.cursor ?? 0;
        source = new EventSource(`/api/events?after=${cursor}&groups=1`);
        let opened = false;
        source.onopen = () => {
          setConnected(true);
          if (opened) {
            void load();
            window.dispatchEvent(new Event("twiggy-groups"));
          }
          opened = true;
        };
        source.onerror = () => setConnected(false);
        source.addEventListener("groups", () => window.dispatchEvent(new Event("twiggy-groups")));
        source.addEventListener("expired", () => {
          ordersDialog.current?.close();
          sheet.current?.close();
          window.dispatchEvent(new Event("twiggy-expired"));
          source?.close();
          setConnected(false);
          setChat(null);
          setError("Session expired. Sign in again.");
        });
        source.onmessage = (e) => {
          const id = Number(e.lastEventId);
          if (!Number.isSafeInteger(id) || id <= cursor) return;
          cursor = id;
          try {
            if (JSON.parse(e.data)?.kind === "order") {
              window.dispatchEvent(new Event("twiggy-orders"));
            }
          } catch {
            // Ignore malformed event payloads so the scheduled reload still runs.
          }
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
          setSyncError(true);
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
    if (chat?.clock?.fixed !== false) return;
    // The browser schedules a refresh. Only the server decides availability.
    let timer: ReturnType<typeof setTimeout> | undefined;
    function refresh() {
      clearTimeout(timer);
      if (document.hidden) return;
      sync.current("reload");
      schedule();
    }
    function schedule() {
      timer = setTimeout(refresh, 60_000 - (Date.now() % 60_000) + 350);
    }
    schedule();
    document.addEventListener("visibilitychange", refresh);
    return () => {
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [chat?.clock?.fixed]);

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
    if (!panel) return;
    if (error || active) panel.scrollTop = panel.scrollHeight;
    else if (latest.current && chat?.reply) {
      // Start at the answer, even if the result grid spans several screens.
      panel.scrollTop +=
        latest.current.getBoundingClientRect().top - panel.getBoundingClientRect().top - 12;
    }
  }, [active, chat?.reply, error]);

  const send = async (text: string) => {
    if (!chat || busy.current || !text.trim() || error || syncError) return;
    busy.current = true;
    const abort = new AbortController();
    inflight.current = abort;
    sheet.current?.close();
    setActive(true);
    setCartError("");
    setMessage(text);
    setAnswer("");
    setTraces([]);
    try {
      await sendTurn(
        chat,
        text.trim(),
        (event) => {
          if (event.type === "tool") {
            setTraces((prev) => [...prev.filter((t) => t.call_id !== event.call_id), event]);
          }
          if (event.type === "text") setAnswer((v) => v + event.text);
          if (event.type === "final") {
            const id = timeline(event.state).current?.id;
            if (id) setPrevious((rows) => [...rows.slice(-7), { id, message: text }]);
            setDraft("");
            revision.current = event.state.revision;
            setChat(event.state);
          }
        },
        AbortSignal.any([abort.signal, AbortSignal.timeout(40000)]),
      );
    } catch (e) {
      if (!abort.signal.aborted) setError(e instanceof Error ? e.message : "Refresh your basket.");
    } finally {
      setMessage("");
      busy.current = false;
      setActive(false);
      sync.current();
    }
  };

  const editCart = async (dishId: string, operation: "set" | "remove", quantity?: number) => {
    if (!chat || !dishId || busy.current || error || syncError) return;
    busy.current = true;
    setCartBusy(true);
    setCartError("");
    try {
      const nextCart = await updateCart(chat.cart.version, dishId, operation, quantity);
      // Invalidate any stale review card and drop drafts tied to the old cart version.
      if (draftCartVersion.current !== nextCart.version) setDraft("");
      setChat((prev) =>
        prev
          ? {
              ...prev,
              cart: nextCart,
              delivery: undefined,
              card: null,
              options: [],
              has_more: false,
            }
          : prev,
      );
    } catch (e) {
      if (e instanceof Error && e.message === "Session expired. Sign in again.") {
        setError(e.message);
        return;
      }
      setCartError(e instanceof Error ? e.message : "Could not update your basket.");
      if (typeof e === "object" && e !== null && "code" in e && e.code === "CART_CHANGED") {
        sync.current("reload");
      }
    } finally {
      busy.current = false;
      setCartBusy(false);
      sync.current();
    }
  };

  const refresh = useCallback(() => sync.current("reload"), []);
  const cart = chat?.cart;
  const card = !active && !expired && !error && !syncError && chat?.card;
  const disabled = active || !!error || syncError;
  const { older, current } = timeline(chat);
  const past = active && current ? [...older, current] : older;
  const prompt = active ? message : previous.find((row) => row.id === current?.id)?.message;
  const starters = (
    <div className="choices">
      {examples.map((t) => (
        <button
          type="button"
          className="chip"
          key={t}
          disabled={!chat || disabled || !!draft.trim()}
          onClick={() => send(t)}
        >
          {t}
          <span className="chip-arrow" aria-hidden="true">
            →
          </span>
        </button>
      ))}
    </div>
  );
  const basket = cart && (
    <Basket
      cart={cart}
      delivery={chat?.delivery}
      send={send}
      editCart={editCart}
      cartBusy={cartBusy}
      cartError={cartError}
      hasCard={!!card}
      disabled={disabled}
    />
  );
  const orders = (chat?.recent ?? []).flatMap((id) => chat?.orders?.[id] ?? []);
  const hasActiveOrder = orders.some((o) => !["DELIVERED", "CANCELLED"].includes(o.status));
  const badge = modeBadge(chat);
  const voice = useVoice({
    revision: chat?.revision ?? 0,
    language: speechLanguage,
    onLanguage: setSpeechLanguage,
    disabled: !chat || disabled,
    hasDraft: !!draft,
    onDraft: (text) => {
      draftRevision.current = chat?.revision;
      draftCartVersion.current = chat?.cart.version;
      setDraft(text);
      composer.current?.focus();
    },
    review:
      card && cart
        ? speechLanguage === "hi-IN"
          ? `${cart.items.map((item) => `${item.quantity} बार ${item.name}`).join(", ")}। कुल ${cart.total} रुपये। अनुमानित समय ${cart.eta_minutes} मिनट। क्या आप पुष्टि करते हैं?`
          : `${cart.items.map((item) => `${item.quantity} times ${item.name}`).join(", ")}. Total ${cart.total} rupees. Estimated delivery ${cart.eta_minutes} minutes. Do you confirm?`
        : "",
  });
  const orbState: OrbState = voice.speaking
    ? "speaking"
    : voice.listening
      ? "listening"
      : active
        ? "thinking"
        : "idle";
  const speechActive = !!(voice.liveFinal || voice.liveInterim);
  return (
    <section className="genie" aria-label="Genie ordering">
      <header className="prefs">
        <div className="spread prefs-top">
          <div className="choices prefs-tags">
            <span className="location">
              <svg
                aria-hidden="true"
                width="14"
                height="14"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2.1"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <path d="M20 10c0 5-8 12-8 12S4 15 4 10a8 8 0 1 1 16 0Z" />
                <circle cx="12" cy="10" r="2.5" />
              </svg>
              {profile.city}
            </span>
            <span className="pill" data-diet={cart?.effective_constraints.diet ?? profile.diet}>
              {cart?.effective_constraints.diet ?? profile.diet}
            </span>
            {(cart?.effective_constraints.exclude_allergens ?? profile.allergens).map((label) => (
              <span key={label} className="pill pill-excl">
                No {human(label)}
              </span>
            ))}
            {chat?.search_guards && (
              <button
                type="button"
                className="chip chip-clear"
                disabled={disabled || !!draft.trim()}
                onClick={() => send("reset search")}
              >
                Clear chat filters ·{" "}
                {[
                  chat.search_guards.diet,
                  ...(chat.search_guards.exclude_allergens ?? []).map((a) => `no ${human(a)}`),
                ]
                  .filter(Boolean)
                  .join(", ")}
              </button>
            )}
          </div>
          <nav aria-label="Workspace actions" className="choices actions">
            <button
              className="link nav-orders"
              type="button"
              disabled={!chat}
              onClick={() => {
                setOrdersOpen(true);
                ordersDialog.current?.showModal();
              }}
            >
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
                <path d="M4 2v20l2-1 2 1 2-1 2 1 2-1 2 1 2-1 2 1V2l-2 1-2-1-2 1-2-1-2 1-2-1-2 1Z" />
                <path d="M8 7h8M8 11h8M8 15h5" />
              </svg>
              <span>Orders</span>
              {orders.length > 0 && (
                <span className={hasActiveOrder ? "nav-badge nav-badge-live num" : "nav-badge num"}>
                  {orders.length}
                </span>
              )}
            </button>
            <Extras
              disabled={!chat || disabled}
              refresh={refresh}
              search={() => send("my usual")}
            />
            <ClaudeCode profile={profile} />
            <button className="link" type="button" onClick={editProfile}>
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
                <circle cx="12" cy="8" r="4" />
                <path d="M5 20a7 7 0 0 1 14 0" />
              </svg>
              <span>Edit profile</span>
            </button>
          </nav>
        </div>
        <div className="prefs-meta">
          {chat?.clock && (
            <small>
              {chat.clock.fixed ? "Demo time" : "Local time"} · {chat.clock.time} IST
            </small>
          )}
          {profile.locationSource === "address" && <small>ETA from saved location</small>}
          {profile.locationSource === "city_median" && (
            <small>
              {profile.adjusted
                ? "Location outside the city area. Using a city-based ETA."
                : "City-based ETA · Approximate location"}
            </small>
          )}
          {profile.distant && (
            <small role="status">
              Location is far from the city centre. Check your delivery address.
            </small>
          )}
          {chat?.search_mode === "local" && <small>Local search</small>}
          {chat?.search_mode === "google" && (
            <small>Messages and menu context may go to Google Gemini. Omit personal details.</small>
          )}
        </div>
      </header>
      <div className="workspace">
        <section className="chat surface" aria-label="Conversation">
          <div className="spread channel">
            <div className="choices">
              <SignalOrb
                state={orbState}
                size="sm"
                speechActive={speechActive}
                levelRef={voice.audioLevelRef}
                speechTick={voice.speechTick}
              />
              <h2>Chat with Genie</h2>
              {badge && <span className={`status-pill ${badge.tone}`}>{badge.label}</span>}
            </div>
            <small className={connected ? "conn conn-on" : "conn"} aria-live="polite">
              {profileNotice || (connected ? "Live updates" : "Connecting…")}
            </small>
          </div>
          <div className="dialogue" ref={dialogue}>
            {!chat?.history?.length && !active && (
              <div className="intro">
                <h3>What would you like to order?</h3>
                <p>Search by dish, spice level, budget, or delivery time.</p>
                {starters}
              </div>
            )}
            {past.map(({ id, traces, reply }, index) => {
              const row = previous.find((r) => r.id === id);
              return (
                <Fragment key={id ?? `legacy-${past.length - index}`}>
                  {row && <p className="sent">{row.message}</p>}
                  <Activity traces={traces} past />
                  <p className="older">{reply}</p>
                </Fragment>
              );
            })}
            {prompt && <p className="sent">{prompt}</p>}
            <Activity traces={active ? traces : (current?.traces ?? [])} active={active} />
            <div ref={latest} aria-busy={active}>
              {active && (
                <p className="reply" aria-hidden="true">
                  {answer || "Checking your basket…"}
                </p>
              )}
              <div aria-live="polite" aria-atomic="true">
                {!active && chat?.reply && <p className="reply">{chat.reply}</p>}
              </div>
            </div>
            {!active && chat?.suggestions && starters}
            {!active && !!chat?.options?.length && (
              <div className="offers">
                {chat?.options?.map((d, index) => (
                  <article className="offer" key={d.dish_id}>
                    <div className="spread">
                      <small>
                        <b>Option {index + 1}</b> · {d.restaurant ?? "Basket kitchen"} · {
                          d.dish_id
                        }{" "}
                      </small>
                      <b>{money(d.price)}</b>
                    </div>
                    <h3 className="offer-title">
                      <DietMark type={d.veg_type} />
                      <span>{d.name}</span>
                    </h3>
                    {(d.availability || d.distance_km != null) && (
                      <small>
                        {d.availability && <>{d.availability} IST</>}
                        {d.availability && d.distance_km != null && " · "}
                        {d.distance_km != null && <>≈ {d.distance_km} km straight line</>}
                      </small>
                    )}
                    {d.prep_minutes != null && (
                      <small>
                        {d.basket_prep_minutes != null && "Basket · "}
                        {d.basket_prep_minutes ?? d.prep_minutes} min prep
                        {d.travel_minutes != null && <> + {d.travel_minutes} min travel</>}
                      </small>
                    )}
                    {(d.quantity ?? 1) > 1 && (
                      <small>{d.quantity} portions · price per portion</small>
                    )}
                    <p className="offer-specs">
                      <span>{d.veg_type}</span> · <span>Spice {d.spice_level}/5</span>{" "}
                      <SpiceMeter level={d.spice_level} /> ·{" "}
                      <span>
                        {chat.cart.items.length ? "Basket ETA" : "ETA"} {d.eta_minutes} min
                      </span>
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
                      aria-label={`Add ${d.dish_id} · ${d.name}`}
                      onClick={() => send(`add ${d.dish_id}`)}
                    >
                      Add to basket +
                    </button>
                  </article>
                ))}
              </div>
            )}
            {!active && chat?.has_more && (
              <button
                type="button"
                className="link"
                disabled={disabled}
                onClick={() => send("more options")}
              >
                Next options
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
                      {d.quantity} × {d.name}{" "}
                    </span>
                    <span>{money(d.line_total)}</span>
                  </div>
                ))}
                <div className="spread">
                  <span>Fees </span>
                  <span>{money(cart.fees)}</span>
                </div>
                <div className="spread total">
                  <strong>Payable </strong>
                  <strong>{money(cart.total)}</strong>
                </div>
                <p>
                  {card.destination} · Estimated delivery {cart.eta_minutes} min
                </p>
                <DeliveryDetails cart={cart} details={chat?.delivery} />
                {!connected ? (
                  <p role="status">Reconnect before confirming.</p>
                ) : (
                  !!draft.trim() && <p role="status">Send or clear your draft before confirming.</p>
                )}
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
                    disabled={disabled || !connected || !!draft.trim()}
                    onClick={() => send("yes")}
                  >
                    {card.high && card.stage === 1 ? "Yes, continue" : "Yes, place order"}
                  </button>
                  <button
                    type="button"
                    disabled={disabled}
                    className="chip"
                    onClick={() => send("edit")}
                  >
                    Edit
                  </button>
                  <button
                    type="button"
                    disabled={disabled}
                    className="chip"
                    onClick={() => send("no")}
                  >
                    No
                  </button>
                </div>
              </section>
            )}
            {syncError && !error && (
              <div role="alert" className="warn banner">
                Basket updates paused. Reconnect before ordering.{" "}
                <button type="button" className="link" onClick={() => sync.current(true)}>
                  Reconnect
                </button>
              </div>
            )}
            {error && (
              <div role="alert" className="warn banner">
                {error}{" "}
                <button
                  className="link"
                  type="button"
                  onClick={() => {
                    setSyncError(true);
                    setError("");
                    setMessage("");
                    setTraces([]);
                    sync.current(true);
                  }}
                >
                  Refresh
                </button>
              </div>
            )}
          </div>
          <VoiceStatus voice={voice} />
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
              placeholder="Try “dosa under ₹300”"
              disabled={!chat || disabled}
              onChange={(e) => {
                voice.cancel();
                draftRevision.current = chat?.revision;
                draftCartVersion.current = chat?.cart.version;
                setDraft(e.target.value);
              }}
            />
            <VoiceButton voice={voice} />
            <button
              type="submit"
              disabled={!chat || disabled || !draft.trim()}
              className="solid"
              aria-label="Send message"
            >
              ↑
            </button>
          </form>
          <VoiceMeta voice={voice} />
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
              {money(cart.total)}{" "}
              {cart.can_preview && cart.eta_minutes !== null ? ` · ${cart.eta_minutes} min` : ""}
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
      <dialog
        onClose={() => setOrdersOpen(false)}
        ref={ordersDialog}
        className="extras orders-modal"
        aria-label="Recent orders"
      >
        <div className="spread orders-modal-head">
          <div className="choices orders-modal-title">
            <h2>Recent orders</h2>
            {orders.length > 0 && <span className="pill num">{orders.length}</span>}
          </div>
          <button type="button" className="link" onClick={() => ordersDialog.current?.close()}>
            Close
          </button>
        </div>
        {orders.length === 0 ? (
          <div className="orders-empty">
            <span className="empty-icon" aria-hidden="true">
              <svg
                aria-hidden="true"
                width="20"
                height="20"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.7"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <path d="M4 2v20l2-1 2 1 2-1 2 1 2-1 2 1 2-1 2 1V2l-2 1-2-1-2 1-2-1-2 1-2-1-2 1Z" />
                <path d="M8 7h8M8 11h8M8 15h5" />
              </svg>
            </span>
            <strong>No orders yet</strong>
            <p>Orders you place appear here for live tracking and cancellation.</p>
          </div>
        ) : (
          <div className="orders-grid">
            {orders.map((o) => (
              <article className="order" key={o.order_id}>
                <div className="order-top">
                  <div className="order-main">
                    <b className="order-id num">Order · {o.order_id.slice(0, 8)}</b>
                    <p className="order-state" data-status={o.status} aria-live="polite">
                      {human(o.status)}
                    </p>
                    <strong className="num order-total">{money(o.total)}</strong>
                  </div>
                  <div className="order-actions">
                    <button
                      className="link"
                      type="button"
                      disabled={disabled}
                      aria-label={`Track order · ${o.order_id.slice(0, 8)}`}
                      onClick={() => {
                        ordersDialog.current?.close();
                        void send(`track ${o.order_id}`);
                      }}
                    >
                      Track order
                    </button>
                    {["PLACED", "ACCEPTED"].includes(o.status) && (
                      <button
                        className="link order-cancel"
                        type="button"
                        disabled={disabled}
                        aria-label={`Cancel order · ${o.order_id.slice(0, 8)}`}
                        onClick={() => void send(`cancel ${o.order_id}`)}
                      >
                        Cancel order
                      </button>
                    )}
                  </div>
                </div>
                {ordersOpen && <OrderEstimate order={o} />}
                <OrderTrack status={o.status} />
              </article>
            ))}
          </div>
        )}
      </dialog>
    </section>
  );
}
