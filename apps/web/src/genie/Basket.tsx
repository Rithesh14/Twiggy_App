import { type Cart, human, money } from "./chat.ts";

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
  return (
    <>
      <div className="spread">
        <h2>Your basket</h2>
        <span className="pill">
          {count} {count === 1 ? "item" : "items"}
        </span>
      </div>
      {count === 0 && (
        <div className="empty">
          <svg
            viewBox="0 0 104 78"
            width="96"
            aria-hidden="true"
            fill="none"
            stroke="currentColor"
            strokeWidth="3.2"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <ellipse cx="52" cy="67" rx="40" ry="6" fill="#e6e5ce" stroke="none" />
            <path d="M21 29h62l-7 31q-1 5-6 5H34q-5 0-6-5Z" fill="#ffb77d" />
            <rect x="16" y="25" width="72" height="9" rx="4" fill="#fff9ea" />
            <path d="m32 27 13-18m27 18L59 9M40 43l2 13m10-13v13m12-13-2 13" />
          </svg>
          <strong>Room for something tasty</strong>
          <p>Choose a dish in chat to see it here.</p>
        </div>
      )}
      {cart.items.map((item) => (
        <div className="line" key={item.dish_id}>
          <div className="spread">
            <strong>{item.name}</strong>
            <b>{money(item.line_total)}</b>
          </div>
          <div className="spread">
            <small>{item.dish_id}</small>
            <div className="counter">
              <button
                type="button"
                disabled={disabled}
                aria-label={
                  item.quantity === 1 ? `Remove ${item.dish_id}` : `Decrease ${item.dish_id}`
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
              <b>{item.quantity}</b>
              <button
                type="button"
                disabled={disabled || item.quantity >= 99}
                aria-label={`Increase ${item.dish_id}`}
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
              onClick={() => send(`swap ${item.dish_id} for less spicy`)}
            >
              Milder swap
            </button>
            <button
              type="button"
              className="link"
              disabled={disabled}
              onClick={() => send(`find a cheaper alternative for ${item.dish_id}`)}
            >
              Cheaper options
            </button>
            <button
              type="button"
              className="link"
              disabled={disabled}
              onClick={() => send(`remove ${item.dish_id}`)}
            >
              Remove
            </button>
          </div>
        </div>
      ))}
      <div className="line">
        <div className="spread">
          <span>Delivery</span>
          <span>{cart.eta_minutes === null ? "—" : `${cart.eta_minutes} min`}</span>
        </div>
        <div className="spread total">
          <strong>Total</strong>
          <strong data-testid="cart-total">{money(cart.total)}</strong>
        </div>
        <p>Budget {money(cart.effective_constraints.max_total)} · No delivery fee</p>
        {count > 0 &&
          cart.blockers.map((reason) => (
            <p className="warn" key={reason}>
              {human(reason)}
            </p>
          ))}
      </div>
      <button
        type="button"
        className="solid full"
        disabled={disabled || !cart.can_preview || hasCard}
        onClick={() => send("review order")}
      >
        {hasCard ? "Review ready in chat" : "Review order"}
      </button>
      <p className="footnote">Simulated orders only. No payment or real delivery.</p>
    </>
  );
}
