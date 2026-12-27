import { DeliveryDetails } from "./DeliveryDetails.tsx";
import { OrderEstimate } from "./OrderEstimate.tsx";
import { groupRequest, sameReview, type Payload } from "./groupApi.ts";
import { useCallback, useEffect, useRef, useState } from "react";
import { basketEta, type Cart, type Chat, type Order, human, money } from "./chat.ts";

type Listing = {
  receipts: string[];
  restaurants: { id: string; name: string }[];
  groups: { cart_id: string; name: string; owner: boolean }[];
};
type Invitation = {
  restaurant: string;
  diet: string;
  excluded: string[];
  count: number;
  already_member?: boolean;
  city_mismatch?: boolean;
  is_open?: boolean;
  cart_id?: string;
};
type Member = { seat: string; name: string };
type Room = {
  delivery?: Chat["delivery"];
  cart_id: string;
  restaurant: string;
  owner: boolean;
  seat: string;
  member_name?: string;
  seats: string[];
  members?: Member[];
  count: number;
  review_active: boolean;
  limit: number;
  effective_limit?: number;
  remaining?: number;
  profile_capped?: boolean;
  mine: Record<string, number>;
  menu: NonNullable<Chat["options"]>;
  city_mismatch?: boolean;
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
const itemUnavailable =
  "That dish is no longer available. Choose another dish from the group menu.";

function memberLabels(room: Room) {
  const list: Member[] =
    room.members && room.members.length > 0
      ? room.members
      : room.seats.map((seat) => ({
          seat,
          name: seat === room.seat ? (room.member_name ?? "") : "",
        }));
  const counts = new Map<string, number>();
  for (const m of list) {
    const key = m.name.trim().toLowerCase();
    if (key) counts.set(key, (counts.get(key) ?? 0) + 1);
  }
  const format = (seat: string, name: string, fallback: string) => {
    const clean = name.trim();
    if (!clean) return `${fallback} ${seat.slice(0, 6)}`;
    return (counts.get(clean.toLowerCase()) ?? 0) > 1 ? `${clean} (${seat.slice(0, 6)})` : clean;
  };
  return {
    list,
    header: format(room.seat, room.member_name ?? "", "Seat"),
    guest: (seat: string, name: string) => format(seat, name, "guest"),
  };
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
  const [copied, setCopied] = useState(false);
  const [pendingSave, setSaving] = useState(false);
  const [stale, setStale] = useState(false);
  const saving = pendingSave || stale;
  const sequence = useRef(0);
  const busy = useRef(false);
  const pending = useRef(false);
  const key = room?.cart_id;
  const reviewId = quote?.confirmation_id;
  const inviteToken = room?.invite;
  useEffect(() => {
    void inviteToken;
    setCopied(false);
  }, [inviteToken]);

  const accept = useCallback(
    (next: Room) => {
      setRoom((old) => ({
        ...next,
        invite: next.invite ?? (old?.expires_at === next.expires_at ? old.invite : null),
      }));
      if (!quote) return;
      if (!sameReview(quote.cart, next.cart)) {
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
  const orderId = order?.order_id;
  const terminal = order?.status === "CANCELLED" || order?.status === "DELIVERED";
  useEffect(() => {
    if (terminal) return;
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
        if (orderId) {
          const result = await groupRequest<{ order: Order }>(
            { order_id: orderId },
            "orders/track",
          );
          if (id === sequence.current) setOrder(result.order);
        } else if (key) {
          const next = await groupRequest<Room | { order_id: string }>({
            action: "read",
            cart_id: key,
            review: reviewId,
          });
          if (id !== sequence.current) return;
          if ("order_id" in next) {
            const result = await groupRequest<{ order: Order }>(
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
          const details = await groupRequest<Invitation>({ action: "inspect", invite });
          if (id === sequence.current) setInfo(details);
        } else {
          const list = await groupRequest<Listing>({ action: "list" });
          if (id === sequence.current) setListing(list);
        }
        if (id === sequence.current) setStale(false);
      } catch (err) {
        if (id === sequence.current) {
          if (
            err instanceof Error &&
            ["ACCESS_LOST", "NOT_FOUND", "FORBIDDEN", "GROUP_CLOSED"].includes(err.message)
          ) {
            setQuote(undefined);
            setInfo(undefined);
            setOrder(undefined);
            setListing(undefined);
            setRoom(undefined);
            setNotice("Group unavailable. Check your invitation or access.");
          } else {
            // Preserve the visible review on a transient outage. While stale,
            // all writes are blocked until accept() rechecks the same quote.
            if (err instanceof Error && err.message === "ITEM_UNAVAILABLE") {
              setQuote(undefined);
              setNotice(itemUnavailable);
            }
            setStale(true);
          }
        }
      } finally {
        polling = false;
        if (pending.current) void load();
      }
    }
    void load();
    window.addEventListener("twiggy-groups", load);
    if (orderId) window.addEventListener("twiggy-orders", load);
    window.addEventListener("focus", load);
    // Recheck time-based changes and recover missed stream notifications.
    const timer = setInterval(load, 12000);
    return () => {
      disposed = true;
      window.removeEventListener("twiggy-groups", load);
      window.removeEventListener("twiggy-orders", load);
      window.removeEventListener("focus", load);
      sequence.current++;
      clearInterval(timer);
    };
  }, [key, orderId, terminal, invite, accept, reviewId]);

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
        code === "TOO_LATE_TO_CANCEL"
          ? "Preparation has started. This order can no longer be cancelled."
          : code === "QUOTE_STALE" || code === "CONFIRMATION_EXPIRED"
            ? "Your review is out of date. Check the basket before reviewing again."
            : code === "ITEM_UNAVAILABLE"
              ? itemUnavailable
              : code === "ACCESS_LOST"
                ? "Group unavailable. Check your invitation or access."
                : code === "ALREADY_MEMBER"
                  ? "You’re already in this group. Open it from Group order."
                  : code === "GROUP_FULL"
                    ? "This group is full (8 of 8 members)."
                    : code === "CITY_CONFLICT"
                      ? "This group is for a different city than your profile. Update your city in Edit profile to join."
                      : code === "RESTAURANT_CLOSED"
                        ? "This kitchen is currently closed."
                        : code === "ALLERGEN_CONFLICT"
                          ? "The group basket contains an excluded allergen. Ask the owner to update it before joining."
                          : code === "SAFETY_UNKNOWN"
                            ? "Food labels could not be verified. Check the basket before trying again."
                            : code === "DIET_CONFLICT"
                              ? "The basket conflicts with shared restrictions. Ask the owner to update it before joining."
                              : code === "BUDGET_EXCEEDED"
                                ? "A spending limit would be exceeded."
                                : code === "ETA_EXCEEDED"
                                  ? "Delivery time exceeds the active limit."
                                  : code === "PROFILE_REQUIRED"
                                    ? "Save your delivery profile before using group orders."
                                    : code === "CART_CHANGED"
                                      ? "Someone edited this group. Check the latest basket."
                                      : code === "INVALID_REQUEST"
                                        ? "Check your contribution limit and agreement box, then try again."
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
      const next = await groupRequest<Room | { closed: true }>({ action, ...version, ...fields });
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
      await groupRequest(
        { ...version, dish_id, operation, quantity, request_id: crypto.randomUUID() },
        "cart",
      );
      pending.current = true;
    });
  }
  function approve() {
    if (!quote || saving) return;
    return run(async () => {
      setQuote(undefined);
      const result = await groupRequest<Quote | { order: Order }>(
        { confirmation_id: quote.confirmation_id, request_id: crypto.randomUUID() },
        "orders/place",
      );
      if ("order" in result) {
        setOrder(result.order);
        setRoom(undefined);
        window.dispatchEvent(new Event("twiggy-group-order"));
      } else {
        setQuote(result);
        setNotice("Above ₹2,000. Check again and confirm a second time.");
      }
    });
  }
  const cart = room?.cart;
  const rules = cart?.effective_constraints;
  const people = room ? memberLabels(room) : undefined;
  const valid = Number.isInteger(+limit) && +limit > 0 && +limit <= 21474836;
  const contribution = (
    <label>
      My contribution limit (₹)
      <input type="number" min={1} value={limit} onChange={(e) => setLimit(e.target.value)} />
      <small>Capped by your saved profile budget if lower.</small>
    </label>
  );
  return (
    <>
      {stale && (
        <p role="alert" className="warn">
          Group updates paused.{" "}
          <button
            type="button"
            className="link"
            onClick={() => window.dispatchEvent(new Event("twiggy-groups"))}
          >
            Retry
          </button>
        </p>
      )}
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
          <p aria-live="polite">
            {order.order_id} · {human(order.status)}
          </p>
          <OrderEstimate key={order.order_id} order={order} />
          <div className="choices">
            {["track", ...(["PLACED", "ACCEPTED"].includes(order.status) ? ["cancel"] : [])].map(
              (action) => (
                <button
                  key={action}
                  aria-label={`${action === "track" ? "Track" : "Cancel"} order · ${order.order_id.slice(0, 8)}`}
                  className="chip"
                  type="button"
                  disabled={saving}
                  onClick={() =>
                    run(async () =>
                      setOrder(
                        (
                          await groupRequest<{ order: Order }>(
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
      ) : room && cart && rules && people ? (
        <section>
          <p>
            <strong>{room.restaurant}</strong> · {room.owner ? "Owner" : "Guest"} · {people.header}{" "}
            · {room.count} of 8 members
          </p>
          <p>
            {rules.diet} ·{" "}
            {rules.exclude_allergens.length
              ? `Exclude ${rules.exclude_allergens.map(human).join(", ")}`
              : "No shared exclusions"}{" "}
            ·{" "}
            {room.profile_capped && room.effective_limit !== undefined
              ? `My limit ${money(room.effective_limit)} (profile budget; entered ${money(room.limit)})`
              : `My limit ${money(room.effective_limit ?? room.limit)}`}
            {room.remaining !== undefined ? ` · ${money(room.remaining)} left` : ""}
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
                {room.invite && Date.parse(room.expires_at) > Date.now() && (
                  <button
                    type="button"
                    className="link"
                    onClick={async () => {
                      const url = `${location.origin + location.pathname}#join=${room.invite}`;
                      try {
                        await navigator.clipboard.writeText(url);
                        setCopied(true);
                        setNotice("Invite link copied.");
                      } catch {
                        setNotice("Select and copy the invite link above.");
                      }
                    }}
                  >
                    {copied ? "Copied" : "Copy link"}
                  </button>
                )}
                <button
                  type="button"
                  className="link"
                  disabled={saving}
                  onClick={() => manage("invite")}
                >
                  New invite link
                </button>
                {people.list
                  .filter((member) => member.seat !== room.seat)
                  .map((member) => (
                    <button
                      type="button"
                      key={member.seat}
                      className="link"
                      disabled={saving}
                      onClick={() => manage("revoke", { seat: member.seat })}
                    >
                      Remove {people.guest(member.seat, member.name)}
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
                    {d.quantity} × {d.name}{" "}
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
                          aria-label={`${delta < 0 ? "Decrease" : "Increase"} mine ${d.dish_id} · ${d.name}`}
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
                      aria-label={`Remove mine · ${d.name}`}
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
              Fees {money(cart.fees)} · {basketEta(cart) ?? "Choose a dish"} ·{" "}
              {rules.max_total == null ? "No group cap" : `Group cap ${money(rules.max_total)}`}
            </p>
            {room.owner && room.delivery && <DeliveryDetails cart={cart} details={room.delivery} />}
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
                    run(async () => setQuote(await groupRequest<Quote>(version, "orders/preview")))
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
            <p>
              {room.city_mismatch
                ? "This kitchen is in a different city than your profile. Update your city in Edit profile to browse its menu."
                : room.profile_capped &&
                    room.effective_limit !== undefined &&
                    room.remaining !== undefined
                  ? `No more items fit within your ${money(room.effective_limit)} profile budget (${money(room.remaining)} left). Remove an item or raise your budget in Edit profile.`
                  : room.remaining !== undefined
                    ? `No more items fit within your ${money(room.remaining)} remaining limit. Remove an item or check restrictions.`
                    : "No further items fit right now. Check the hours, limits and restrictions."}
            </p>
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
                aria-label={`Add ${d.dish_id} · ${d.name}`}
                onClick={() => edit(d.dish_id, "add")}
              >
                Add {d.dish_id}
              </button>
            </div>
          ))}
        </section>
      ) : invite ? (
        info &&
        (info.already_member && info.cart_id ? (
          <>
            <p>
              You’re already in <strong>{info.restaurant}</strong> ({info.count} of 8 seats).
            </p>
            <button
              className="solid"
              type="button"
              disabled={saving}
              onClick={() => manage("read", { cart_id: info.cart_id })}
            >
              Open group
            </button>
          </>
        ) : (
          <>
            <p>
              Join {info.restaurant} · {info.count} of 8 seats · {info.diet}
            </p>
            {!!info.excluded.length && <p>Excludes {info.excluded.map(human).join(", ")}</p>}
            {info.city_mismatch && (
              <p role="alert" className="warn">
                This group is for a different city than your profile. Change your city in Edit
                profile to join.
              </p>
            )}
            {info.is_open === false && (
              <p role="alert" className="warn">
                This kitchen is currently closed.
              </p>
            )}
            {info.count >= 8 && (
              <p role="alert" className="warn">
                This group is full (8 of 8 members).
              </p>
            )}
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
              disabled={
                saving ||
                !consent ||
                !valid ||
                info.city_mismatch ||
                info.is_open === false ||
                info.count >= 8
              }
              onClick={() => manage("join", { invite, consent, limit: +limit })}
            >
              Join group
            </button>
          </>
        ))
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
                        (await groupRequest<{ order: Order }>({ order_id: id }, "orders/track"))
                          .order,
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
