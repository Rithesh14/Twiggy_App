import { useEffect, useRef, useState } from "react";

type Point = { latitude: number; longitude: number };
type Selection = { kind: "saved" | "city" } | { kind: "confirmed"; point: Point };

const maxAccuracyMetres = 1000;

export function useDeliveryLocation(hasSavedPoint: boolean) {
  const [selected, setSelected] = useState<Selection>({ kind: hasSavedPoint ? "saved" : "city" });
  const [candidate, setCandidate] = useState<{ point: Point; accuracy: number }>();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const request = useRef(0);

  // The browser's one-shot location request cannot be aborted.
  useEffect(
    () => () => {
      request.current++;
    },
    [],
  );

  function reset() {
    request.current++;
    setSelected({ kind: "city" });
    setCandidate(undefined);
    setPending(false);
    setError("");
  }

  function locate() {
    const generation = ++request.current;
    setError("");
    setPending(true);
    function fail(message: string) {
      if (generation !== request.current) return;
      setPending(false);
      setError(message);
    }
    try {
      if (!navigator.geolocation) return fail("Location is unavailable in this browser.");
      navigator.geolocation.getCurrentPosition(
        ({ coords }) => {
          if (generation !== request.current) return;
          const { latitude, longitude, accuracy } = coords;
          if (!Number.isFinite(accuracy) || accuracy < 0 || accuracy > maxAccuracyMetres) {
            return fail("Location is too imprecise. Try again closer to a window.");
          }
          if (!(Math.abs(latitude) <= 90 && Math.abs(longitude) <= 180)) {
            return fail("Couldn’t verify your location. Try again.");
          }
          setPending(false);
          setCandidate({ point: { latitude, longitude }, accuracy: Math.ceil(accuracy) });
        },
        (reason) =>
          fail(
            reason.code === 1
              ? "Location permission denied."
              : reason.code === 3
                ? "Location request timed out. Try again."
                : "Couldn’t find your location. Try again.",
          ),
        { enableHighAccuracy: true, maximumAge: 0, timeout: 10000 },
      );
    } catch {
      fail("Location is unavailable in this browser.");
    }
  }

  const fields =
    selected.kind === "confirmed"
      ? selected.point
      : selected.kind === "city"
        ? { use_city_estimate: true }
        : {};
  const control = (
    <div className="delivery-point">
      <div role="status">
        {error && <p className="point-error">{error}</p>}
        {pending ? (
          "Finding your location…"
        ) : candidate ? (
          <>
            <strong>Are you at the delivery address above?</strong>
            <p>
              Accurate to about {candidate.accuracy} m. Saving your profile will store this location
              for delivery estimates.
            </p>
          </>
        ) : selected.kind === "confirmed" ? (
          "Location confirmed. Save your profile to use this point."
        ) : selected.kind === "saved" ? (
          "Using your saved delivery location."
        ) : (
          "Using a city estimate. At the delivery address? Use your location for a more precise ETA."
        )}
      </div>
      <div className="point-actions">
        {candidate ? (
          <button
            type="button"
            onClick={() => {
              setSelected({ kind: "confirmed", point: candidate.point });
              setCandidate(undefined);
            }}
          >
            Confirm delivery location
          </button>
        ) : (
          !pending && (
            <button type="button" onClick={locate}>
              Use my current location
            </button>
          )
        )}
        {(pending || candidate || selected.kind !== "city") && (
          <button type="button" onClick={reset}>
            Use city estimate
          </button>
        )}
      </div>
    </div>
  );
  return { fields, reset, control, waiting: pending || !!candidate };
}
