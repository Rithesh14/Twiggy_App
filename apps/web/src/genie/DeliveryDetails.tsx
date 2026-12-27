import type { Cart, Chat } from "./chat.ts";

// Display the verified split only when it agrees with this basket's ETA.
export function DeliveryDetails({
  cart,
  details,
  compact = false,
}: {
  cart: Cart;
  details: Chat["delivery"];
  compact?: boolean;
}) {
  if (!details || !cart.items.length || cart.blockers.includes("CITY_CONFLICT")) return null;
  const {
    prep_minutes: prep,
    travel_minutes: travel,
    distance_km: distance,
    availability,
  } = details;
  if (!details.is_open) {
    return (
      <div className="delivery-details warn">
        {availability}
        {availability.includes(":") && " IST"}
      </div>
    );
  }
  const split = prep != null && travel != null && prep + travel === cart.eta_minutes;
  return (
    <div className="delivery-details">
      {split && (
        <div className="num">
          {prep} min prep + {travel} min travel
        </div>
      )}
      {!compact && cart.items.length > 1 && split && (
        <div>Items cook together. The slowest one sets prep time.</div>
      )}
      {!compact && distance != null && (
        <div>
          ≈ {distance} km straight line ·{" "}
          {details.location_source === "city_median" ? "City estimate" : "Saved location"}
        </div>
      )}
      <div>{availability} IST</div>
    </div>
  );
}
