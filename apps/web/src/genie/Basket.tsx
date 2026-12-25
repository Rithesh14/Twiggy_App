import { type Cart, human, money } from "./chat.ts";

const BLOCKER_LABELS: Record<string, string> = {
  CITY_CONFLICT: "Item is from a different city than your profile",
  DIET_CONFLICT: "Conflicts with your current diet",
  ALLERGEN_CONFLICT: "Contains an excluded allergen",
  ETA_EXCEEDED: "Exceeds the delivery time limit",
  BUDGET_EXCEEDED: "Exceeds your active budget limit",
  RESTAURANT_CLOSED: "This kitchen is currently closed",
  ITEM_UNAVAILABLE: "This item is no longer available",
};

export function Basket({
  cart,
  send,
  disabled,
  hasCard,
}: {
  cart: Cart;
  send: (message: string) => void;
  disabled: boolean;
  hasCard: boolean;
}) {
  const count = cart.items.reduce((sum, line) => sum + line.quantity, 0);
  const cityConflict = cart.blockers.includes("CITY_CONFLICT");
  const hasBlockers = count > 0 && cart.blockers.length > 0;
  return (
    <div className="basket-inner">
      <div className="spread basket-head">
        <h2>Your basket</h2>
        <span className="pill num">
          {count} {count === 1 ? "item" : "items"}
        </span>
      </div>
      <div className="basket-scroll">
        {hasBlockers && (
          <div className="conflict-card" role="alert">
            <strong>Conflicts with your profile</strong>
            <p>Searches stay locked to this item’s kitchen until you remove it.</p>
            <ul>
              {cart.blockers.map((reason) => (
                <li key={reason}>{BLOCKER_LABELS[reason] ?? human(reason)}</li>
              ))}
            </ul>
            {cart.items.length === 1 && cart.items[0] && (
              <button
                type="button"
                className="chip chip-conflict"
                disabled={disabled}
                onClick={() => send(`remove ${cart.items[0]?.dish_id}`)}
              >
                Remove item to search all kitchens
              </button>
            )}
          </div>
        )}
        {count === 0 && (
          <div className="empty">
            <svg
              viewBox="0 0 104 78"
              width="84"
              aria-hidden="true"
              fill="none"
              stroke="currentColor"
              strokeWidth="3.2"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <ellipse cx="52" cy="67" rx="40" ry="6" fill="#eceae0" stroke="none" />
              <path d="M21 29h62l-7 31q-1 5-6 5H34q-5 0-6-5Z" fill="#ffb77d" />
              <rect x="16" y="25" width="72" height="9" rx="4" fill="#fff9ea" />
              <path d="m32 27 13-18m27 18L59 9M40 43l2 13m10-13v13m12-13-2 13" />
            </svg>
            <strong>Your basket is empty</strong>
            <p>Pick a dish to see your total and delivery time.</p>
          </div>
        )}
        {cart.items.map((item, index) => (
          <div className="line" key={item.dish_id}>
            <div className="spread">
              <strong>{item.name} </strong>
              <b className="num">{money(item.line_total)}</b>
            </div>
            <div className="spread">
              <small>
                Item {index + 1} · {item.dish_id}
              </small>
              <div className="counter">
                <button
                  type="button"
                  disabled={disabled}
                  aria-label={
                    item.quantity === 1
                      ? `Remove ${item.dish_id} · ${item.name}`
                      : `Decrease ${item.dish_id} · ${item.name}`
                  }
                  onClick={() =>
                    send(
                      item.quantity === 1
                        ? `remove ${item.dish_id}`
                        : `set ${item.dish_id} to ${item.quantity - 1}`,
                    )
                  }
                >
                  −
                </button>
                <b className="num">{item.quantity}</b>
                <button
                  type="button"
                  disabled={disabled || item.quantity >= 99}
                  aria-label={`Increase ${item.dish_id} · ${item.name}`}
                  onClick={() => send(`set ${item.dish_id} to ${item.quantity + 1}`)}
                >
                  +
                </button>
              </div>
            </div>
            <div className="choices">
              <button
                type="button"
                className="link"
                disabled={disabled}
                aria-label={`Milder swap · ${item.name}`}
                onClick={() => send(`swap ${item.dish_id} for less spicy`)}
              >
                Milder swap
              </button>
              <button
                type="button"
                className="link"
                disabled={disabled}
                aria-label={`Cheaper options · ${item.name}`}
                onClick={() => send(`find a cheaper alternative for ${item.dish_id}`)}
              >
                Cheaper options
              </button>
              <button
                type="button"
                className="link"
                disabled={disabled}
                aria-label={`Remove · ${item.name}`}
                onClick={() => send(`remove ${item.dish_id}`)}
              >
                Remove
              </button>
            </div>
          </div>
        ))}
      </div>
      <div className="basket-footer">
        <div className="spread">
          <span>Estimated time</span>
          <span className={cityConflict ? "warn num" : "num"}>
            {cart.eta_minutes === null
              ? "—"
              : cityConflict
                ? `${cart.eta_minutes} min · different city`
                : `${cart.eta_minutes} min`}
          </span>
        </div>
        <div className="spread total">
          <strong>Total</strong>
          <strong className="num" data-testid="cart-total">
            {money(cart.total)}
          </strong>
        </div>
        <p className="num basket-meta">
          {cart.effective_constraints.max_total == null
            ? "No budget limit"
            : `Budget ${money(cart.effective_constraints.max_total)}`}{" "}
          · {cart.fees ? `Fees ${money(cart.fees)}` : "No delivery fee"}
        </p>
        <button
          type="button"
          className="solid full"
          disabled={disabled || !cart.can_preview || hasCard}
          onClick={() => send("review order")}
        >
          {hasCard ? "Review ready in chat" : "Review order"}
        </button>
        {hasBlockers && (
          <p className="footnote warn">Resolve the conflicts above before reviewing.</p>
        )}
        <p className="footnote">Simulated orders only. No payment or real delivery.</p>
      </div>
    </div>
  );
}
