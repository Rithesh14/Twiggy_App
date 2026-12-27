import { useEffect, useState } from "react";
import type { Order } from "./chat.ts";

function minutes(value: unknown): value is number {
  return typeof value === "number" && Number.isSafeInteger(value) && value >= 0;
}

export function OrderEstimate({ order }: { order: Order }) {
  const id = order.order_id;
  const [estimate, setEstimate] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const response = await fetch(`/api/orders/${encodeURIComponent(id)}/estimate`, {
          signal: AbortSignal.any([controller.signal, AbortSignal.timeout(10000)]),
          cache: "no-store",
        });
        if (response.status === 401) window.dispatchEvent(new Event("twiggy-expired"));
        if (!response.ok) throw new Error();
        const {
          eta_minutes: eta,
          prep_minutes: prep,
          travel_minutes: travel,
        } = await response.json();
        if (!minutes(eta)) throw new Error();
        const split =
          minutes(prep) && minutes(travel) && prep + travel === eta
            ? ` · ${prep} min prep + ${travel} min travel`
            : "";
        if (!controller.signal.aborted) setEstimate(`Original ETA ${eta} min${split}`);
      } catch {
        if (!controller.signal.aborted) setEstimate("Original ETA unavailable");
      }
    }
    void load();
    return () => controller.abort();
  }, [id]);
  return (
    <div className="order-timing">
      {estimate && <div className="num">{estimate}</div>}
      {order.status !== "CANCELLED" && (
        <div>
          Simulation runs for 2 min 30 sec from placement.
          {["PLACED", "ACCEPTED"].includes(order.status) && " Cancel before preparation starts."}
        </div>
      )}
    </div>
  );
}
