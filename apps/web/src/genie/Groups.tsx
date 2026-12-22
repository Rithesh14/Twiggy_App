import { useCallback, useEffect, useRef, useState } from "react";
import { type Cart, type Chat, type Order, human, money } from "./chat.ts";

type Listing = {
  receipts: string[];
  restaurants: { id: string; name: string }[];
  groups: { cart_id: string; name: string; owner: boolean }[];
};
type Invitation = { restaurant: string; diet: string; excluded: string[]; count: number };
type Room = {
  cart_id: string;
  restaurant: string;
  owner: boolean;
  seat: string;
  seats: string[];
  count: number;
  review_active: boolean;
  limit: number;
  mine: Record<string, number>;
  menu: NonNullable<Chat["options"]>;
  cart: Cart;
  invite: string | null;
  expires_at: string;
};
type Quote = {
  confirmation_id: string;
  cart: Cart;
  delivery_label: string;
  expires_at: string;
  requires_second_confirmation: boolean;
};
type Payload = Record<string, unknown>;

async function request<T>(data: Payload, path = "groups"): Promise<T> {
  const response = await fetch(`/api/${path}`, {
    method: path === "cart" ? "PATCH" : "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
    signal: AbortSignal.timeout(15000),
  });
  const result = await response.json();
  if ((!response.ok || result.ok === false) && result.code !== "RECONFIRM_REQUIRED") {
    throw new Error(typeof result.code === "string" ? result.code : result.error || "UNAVAILABLE");
  }
  return result;
}

export function Groups({ invite }: { invite: string | undefined }) {
  const [listing, setListing] = useState<Listing>();
  const [info, setInfo] = useState<Invitation>();
  const [restaurant, setRestaurant] = useState("");
  const [limit, setLimit] = useState("1000");
  const [consent, setConsent] = useState(false);
  const [room, setRoom] = useState<Room>();
  const [quote, setQuote] = useState<Quote>();
  const [order, setOrder] = useState<Order>();
  const [notice, setNotice] = useState("");
  const [saving, setSaving] = useState(false);
  const sequence = useRef(0);
  const busy = useRef(false);
  const pending = useRef(false);
  const key = room?.cart_id;

  const accept = useCallback(
    (next: Room) => {
      setRoom((old) => ({
        ...next,
        invite: next.invite ?? (old?.expires_at === next.expires_at ? old.invite : null),
      }));
      if (!quote) return;
      if (JSON.stringify(quote.cart) !== JSON.stringify(next.cart)) {
        setQuote(undefined);
        setNotice(
          quote.cart.total === next.cart.total
            ? "The group changed. Review the basket again."
            : `Group total changed from ${money(quote.cart.total)} to ${money(next.cart.total)}. Review the basket again.`,
        );
      } else if (Date.parse(quote.expires_at) <= Date.now()) {
        setQuote(undefined);
        setNotice("Your review expired. Review the basket again.");
      } else if (!next.review_active) {
        setQuote(undefined);
        setNotice("This review was replaced. Review the group again.");
      }
    },
    [quote],
  );
  useEffect(() => {
    if (order) return;
    let polling = false;
    let disposed = false;
    async function load() {
      if (disposed) return;
      if (polling || busy.current) {
        pending.current = true;
        return;
      }
      pending.current = false;
      polling = true;
      const id = ++sequence.current;
      try {
        if (key) {
          const next = await request<Room | { order_id: string }>({
            action: "read",
            cart_id: key,
            review: quote?.confirmation_id,
          });
          if (id !== sequence.current) return;
          if ("order_id" in next) {
            const result = await request<{ order: Order }>(
              { order_id: next.order_id },
              "orders/track",
            );
            if (id === sequence.current) {
              setOrder(result.order);
              setRoom(undefined);
              setQuote(undefined);
            }
          } else accept(next);
        } else if (invite) {
          const details = await request<Invitation>({ action: "inspect", invite });
          if (id === sequence.current) setInfo(details);
        } else {
          const list = await request<Listing>({ action: "list" });
          if (id === sequence.current) setListing(list);
        }
      } catch {
        if (id === sequence.current) {
          setQuote(undefined);
          setInfo(undefined);
          setListing(undefined);
          setNotice("Group unavailable. Check the invitation or reopen to reconnect.");
          setRoom(undefined);
        }
      } finally {
        polling = false;
        if (pending.current) void load();
      }
    }
    void load();
    window.addEventListener("twiggy-groups", load);
    window.addEventListener("focus", load);
    // Recheck time-based changes and recover missed stream notifications.
    const timer = setInterval(load, 12000);
    return () => {
      disposed = true;
      window.removeEventListener("twiggy-groups", load);
      window.removeEventListener("focus", load);
      sequence.current++;
      clearInterval(timer);
    };
  }, [key, order, invite, accept, quote]);

  async function run(fn: () => Promise<void>) {
    if (busy.current) return;
    busy.current = true;
    sequence.current++;
    setSaving(true);
    setNotice("");
    try {
      await fn();
    } catch (e) {
      setQuote(undefined);
      pending.current = true;
      const code = e instanceof Error ? e.message : "";
      setNotice(
        code === "DIET_CONFLICT"
          ? "The basket conflicts with shared restrictions. Ask the owner to update it before joining."
          : code === "BUDGET_EXCEEDED"
            ? "A spending limit would be exceeded."
            : code === "CART_CHANGED"
              ? "Someone edited this group. Check the latest basket."
              : "Could not verify this action. Check your group before trying again.",
      );
    } finally {
      busy.current = false;
      setSaving(false);
      if (pending.current) window.dispatchEvent(new Event("twiggy-groups"));
    }
  }

  const version = { cart_id: key, expected_version: room?.cart.version };
  function manage(action: string, fields: Payload = {}) {
    return run(async () => {
      const next = await request<Room | { closed: true }>({ action, ...version, ...fields });
      if ("closed" in next) {
        setRoom(undefined);
        setQuote(undefined);
        setInfo(undefined);
        setListing(undefined);
        setNotice("You’ve left this group.");
      } else accept(next);
    });
  }
  function edit(dish_id: string, operation: string, quantity?: number) {
    return run(async () => {
      setQuote(undefined);
      await request(
        { ...version, dish_id, operation, quantity, request_id: crypto.randomUUID() },
        "cart",
      );
      pending.current = true;
    });
  }
  function approve() {
    if (!quote) return;
    return run(async () => {
      setQuote(undefined);
      const result = await request<Quote | { order: Order }>(
        { confirmation_id: quote.confirmation_id, request_id: crypto.randomUUID() },
        "orders/place",
      );
      if ("order" in result) {
        setOrder(result.order);
        setRoom(undefined);
      } else {
        setQuote(result);
        setNotice("Above ₹2,000. Check again and confirm a second time.");
      }
    });
  }
  const cart = room?.cart;
  const rules = cart?.effective_constraints;
  const valid = Number.isInteger(+limit) && +limit > 0 && +limit <= 21474836;
  const contribution = (
    <label>
      My contribution limit (₹)
      <input type="number" min={1} value={limit} onChange={(e) => setLimit(e.target.value)} />
    </label>
  );
  return (
    <>
      {notice && (
        <p role="status" className="warn">
          {notice}
        </p>
      )}
      {order ? (
        <section className="review">
          <h3>
            {order.status === "CANCELLED" ? "Group order cancelled" : "Group order placed"} ·{" "}
            {money(order.total)}
          </h3>
          <p>
            {order.order_id} · {human(order.status)}
          </p>
          <div className="choices">
            {["track", ...(["PLACED", "ACCEPTED"].includes(order.status) ? ["cancel"] : [])].map(
              (action) => (
                <button
                  key={action}
                  className="chip"
                  type="button"
                  disabled={saving}
                  onClick={() =>
                    run(async () =>
                      setOrder(
                        (
                          await request<{ order: Order }>(
                            { order_id: order.order_id },
                            `orders/${action}`,
                          )
                        ).order,
                      ),
                    )
                  }
                >
                  {action === "track" ? "Track" : "Cancel"} order
                </button>
              ),
            )}
          </div>
        </section>
      ) : room && cart && rules ? (
        <section>
          <p>
            <strong>{room.restaurant}</strong> · {room.owner ? "Owner" : "Guest"} · Seat{" "}
            {room.seat.slice(0, 6)} · {room.count} of 8 members
          </p>
          <p>
            {rules.diet} ·{" "}
            {rules.exclude_allergens.length
              ? `Exclude ${rules.exclude_allergens.map(human).join(", ")}`
              : "No shared exclusions"}{" "}
            · My limit {money(room.limit)}
          </p>
          {room.owner && (
            <>
              {room.invite && Date.parse(room.expires_at) > Date.now() && (
                <label>
                  Invite link
                  <input
                    readOnly
                    value={`${location.origin + location.pathname}#join=${room.invite}`}
                    onFocus={(e) => e.target.select()}
                  />
                </label>
              )}
              <small>Links last 15 minutes. Send privately to invited guests only.</small>
              <div className="choices">
                <button
                  type="button"
                  className="link"
                  disabled={saving}
                  onClick={() => manage("invite")}
                >
                  New invite link
                </button>
                {room.seats
                  .filter((seat) => seat !== room.seat)
                  .map((seat) => (
                    <button
                      type="button"
                      key={seat}
                      className="link"
                      disabled={saving}
                      onClick={() => manage("revoke", { seat })}
                    >
                      Remove guest {seat.slice(0, 6)}
                    </button>
                  ))}
              </div>
            </>
          )}
          <section className="review">
            {cart.items.map((d) => (
              <div className="group-line" key={d.dish_id}>
                <div className="spread">
                  <span>
                    {d.quantity} × {d.name}
                  </span>
                  <b>{money(d.line_total)}</b>
                </div>
                {room.mine[d.dish_id] && (
                  <div className="choices">
                    {[-1, 1].map((delta) => {
                      const n = (room.mine[d.dish_id] ?? 0) + delta;
                      return (
                        <button
                          type="button"
                          className="chip"
                          key={delta}
                          aria-label={`${delta < 0 ? "Decrease" : "Increase"} mine ${d.dish_id}`}
                          disabled={
                            saving ||
                            n < 1 ||
                            n > 99 ||
                            (delta > 0 && !room.menu.some((item) => item.dish_id === d.dish_id))
                          }
                          onClick={() => edit(d.dish_id, "set", n)}
                        >
                          {delta < 0 ? "−" : "+"}
                        </button>
                      );
                    })}
                    <button
                      type="button"
                      className="link"
                      disabled={saving}
                      onClick={() => edit(d.dish_id, "remove")}
                    >
                      Remove mine ({room.mine[d.dish_id]})
                    </button>
                  </div>
                )}
              </div>
            ))}
            <h3>Group total {money(cart.total)}</h3>
            <p>
              Fees {money(cart.fees)} ·{" "}
              {cart.eta_minutes ? `${cart.eta_minutes} min` : "Choose a dish"} · Group cap{" "}
              {money(rules.max_total)}
            </p>
            {cart.items.length > 0 &&
              cart.blockers.map((b) => (
                <p className="warn" key={b}>
                  {human(b)}
                </p>
              ))}
            {room.owner &&
              cart.can_preview &&
              (quote ? (
                <>
                  <p>
                    {quote.delivery_label} · Until {new Date(quote.expires_at).toLocaleTimeString()}
                  </p>
                  {quote.requires_second_confirmation && (
                    <p>Two approvals required above ₹2,000.</p>
                  )}
                  <button className="solid" type="button" disabled={saving} onClick={approve}>
                    {quote.requires_second_confirmation
                      ? "Continue to second review"
                      : "Confirm group order"}
                  </button>
                  <button className="link" type="button" onClick={() => setQuote(undefined)}>
                    Back to editing
                  </button>
                </>
              ) : (
                <button
                  className="solid"
                  type="button"
                  disabled={saving}
                  onClick={() =>
                    run(async () => setQuote(await request<Quote>(version, "orders/preview")))
                  }
                >
                  Review group
                </button>
              ))}
          </section>
          <button
            className="link"
            type="button"
            disabled={saving}
            onClick={() => manage(room.owner ? "close" : "leave")}
          >
            {room.owner ? "End group" : "Leave group"}
          </button>
          <h3 className="group-line">Menu</h3>
          {!room.menu.length && (
            <p>No further items fit right now. Check the hours, limits and restrictions.</p>
          )}
          {room.menu.map((d) => (
            <div key={d.dish_id} className="group-line spread">
              <div>
                <strong>{d.name}</strong> · {money(d.price)}
                <br />
                <small>
                  {d.veg_type} · Spice {d.spice_level}/5 ·{" "}
                  {d.allergens.length
                    ? `Contains ${d.allergens.map(human).join(", ")}`
                    : "No listed allergens"}
                </small>
              </div>
              <button
                className="chip"
                type="button"
                disabled={saving}
                onClick={() => edit(d.dish_id, "add")}
              >
                Add {d.dish_id}
              </button>
            </div>
          ))}
        </section>
      ) : invite ? (
        info && (
          <>
            <p>
              Join {info.restaurant} · {info.count} of 8 seats · {info.diet}
            </p>
            {!!info.excluded.length && <p>Excludes {info.excluded.map(human).join(", ")}</p>}
            {contribution}
            <label>
              <input
                type="checkbox"
                checked={consent}
                onChange={(e) => setConsent(e.target.checked)}
              />{" "}
              I agree to share food restrictions and basket items with this group. Only the owner
              can order. Restrictions stay if I leave.
            </label>
            <button
              className="solid"
              type="button"
              disabled={saving || !consent || !valid}
              onClick={() => manage("join", { invite, consent, limit: +limit })}
            >
              Join group
            </button>
          </>
        )
      ) : (
        listing && (
          <>
            {listing.receipts.map((id) => (
              <div key={id} className="group-line">
                <button
                  className="link"
                  type="button"
                  disabled={saving}
                  onClick={() =>
                    run(async () =>
                      setOrder(
                        (await request<{ order: Order }>({ order_id: id }, "orders/track")).order,
                      ),
                    )
                  }
                >
                  Track group order · {id.slice(0, 8)}
                </button>
              </div>
            ))}
            {listing.groups.map((g) => (
              <div key={g.cart_id} className="group-line">
                <button
                  className="link"
                  type="button"
                  disabled={saving}
                  onClick={() => manage("read", { cart_id: g.cart_id })}
                >
                  Resume {g.name} · {g.owner ? "Owner" : "Guest"}
                </button>
              </div>
            ))}
            <p>
              Start a separate basket for up to eight people. Everyone shares food restrictions and
              items. Your profile budget sets the visible group cap. Only you can review delivery
              and order.
            </p>
            <label>
              Restaurant
              <select value={restaurant} onChange={(e) => setRestaurant(e.target.value)}>
                <option value="">
                  {listing.restaurants.length ? "Choose a kitchen" : "No kitchens open"}
                </option>
                {listing.restaurants.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name}
                  </option>
                ))}
              </select>
            </label>
            {contribution}
            <button
              className="solid"
              type="button"
              disabled={saving || !valid || !restaurant}
              onClick={() => manage("create", { restaurant_id: restaurant, limit: +limit })}
            >
              Start group
            </button>
          </>
        )
      )}
    </>
  );
}
