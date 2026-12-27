import { DeliveryDetails } from "./DeliveryDetails.tsx";
import { basketEta, type Cart, type Chat, human, money } from "./chat.ts";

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
  delivery,
  send,
  editCart,
  cartBusy,
  cartError,
  disabled,
  hasCard,
}: {
  cart: Cart;
  delivery: Chat["delivery"];
  send: (message: string) => void;
  editCart: (dishId: string, operation: "set" | "remove", quantity?: number) => void;
  cartBusy: boolean;
  cartError: string;
  disabled: boolean;
  hasCard: boolean;
}) {
  const count = cart.items.reduce((sum, line) => sum + line.quantity, 0);
  const cityConflict = cart.blockers.includes("CITY_CONFLICT");
  const hasBlockers = count > 0 && cart.blockers.length > 0;
  return (
    <div className={cartBusy ? "basket-inner is-updating" : "basket-inner"} aria-busy={cartBusy}>
      <div className="spread basket-head">
        <h2>Your basket</h2>
        <span className="pill num">
          {count} {count === 1 ? "item" : "items"}
        </span>
      </div>
      <div className="basket-scroll">
        {hasBlockers && (
          <div className="conflict-card" role="alert">
            <strong>Basket needs attention</strong>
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
                onClick={() => editCart(cart.items[0]?.dish_id ?? "", "remove")}
              >
                Remove item to search all kitchens
              </button>
            )}
          </div>
        )}
        {count === 0 && (
          <div className="empty">
            <span className="empty-icon" aria-hidden="true">
              <svg
                aria-hidden="true"
                viewBox="0 0 24 24"
                width="20"
                height="20"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.6"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <path d="M6 2 3 6v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6l-3-4Z" />
                <path d="M3 6h18" />
                <path d="M16 10a4 4 0 0 1-8 0" />
              </svg>
            </span>
            <strong>Your basket is empty</strong>
            <p>Ask Genie or pick a dish to see your total and delivery time.</p>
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
                    item.quantity === 1
                      ? editCart(item.dish_id, "remove")
                      : editCart(item.dish_id, "set", item.quantity - 1)
                  }
                >
                  −
                </button>
                <b className="num">{item.quantity}</b>
                <button
                  type="button"
                  disabled={disabled || item.quantity >= 99}
                  aria-label={`Increase ${item.dish_id} · ${item.name}`}
                  onClick={() => editCart(item.dish_id, "set", item.quantity + 1)}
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
                onClick={() => editCart(item.dish_id, "remove")}
              >
                Remove
              </button>
            </div>
          </div>
        ))}
      </div>
      <div className="basket-footer">
        <div className="spread">
          <span>Estimated delivery</span>
          <span className={cityConflict ? "warn num" : "num"}>{basketEta(cart) ?? "—"}</span>
        </div>
        <DeliveryDetails cart={cart} details={delivery} compact />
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
        {cartError && (
          <p className="cart-error" role="alert">
            {cartError}
          </p>
        )}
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
        <p className="footnote">No real payment or delivery.</p>
      </div>
    </div>
  );
}
