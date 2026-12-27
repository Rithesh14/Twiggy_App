import { useEffect, useRef, useState } from "react";

type Point = { latitude: number; longitude: number };
type Resolved = {
  resolved: boolean;
  address: string | null;
  city: string | null;
  rawCity: string | null;
  nearest: boolean;
  distanceKm: number | null;
};
type Candidate = Resolved & { point: Point; accuracy: number };
type Selection = { kind: "saved" | "city" } | { kind: "confirmed"; point: Point };

const maxAccuracyMetres = 1000;
const emptyResolved: Resolved = {
  resolved: false,
  address: null,
  city: null,
  rawCity: null,
  nearest: false,
  distanceKm: null,
};

async function lookupAddress(point: Point): Promise<Resolved> {
  try {
    const response = await fetch("/api/location/reverse", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(point),
    });
    if (!response.ok) return emptyResolved;
    const data = (await response.json()) as {
      resolved?: unknown;
      address?: unknown;
      city?: unknown;
      raw_city?: unknown;
      nearest?: unknown;
      distance_km?: unknown;
    };
    return {
      resolved: data.resolved === true,
      address: typeof data.address === "string" && data.address ? data.address : null,
      city: typeof data.city === "string" && data.city ? data.city : null,
      rawCity: typeof data.raw_city === "string" && data.raw_city ? data.raw_city : null,
      nearest: data.nearest === true,
      distanceKm:
        typeof data.distance_km === "number" && Number.isFinite(data.distance_km)
          ? data.distance_km
          : null,
    };
  } catch {
    return emptyResolved;
  }
}

export function useDeliveryLocation(
  hasSavedPoint: boolean,
  currentCity: string,
  onApply?: (address: string | null, city: string | null) => void,
) {
  const [selected, setSelected] = useState<Selection>({ kind: hasSavedPoint ? "saved" : "city" });
  const [hadConfirmed, setHadConfirmed] = useState(false);
  const [candidate, setCandidate] = useState<Candidate>();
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
          const point = { latitude, longitude };
          void lookupAddress(point).then((place) => {
            if (generation !== request.current) return;
            setPending(false);
            setCandidate({ point, accuracy: Math.ceil(accuracy), ...place });
          });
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
  const cityLabel = currentCity ? ` for ${currentCity}` : "";
  const control = (
    <div className="delivery-point">
      <div role="status">
        {error && <p className="point-error">{error}</p>}
        {pending ? (
          "Finding your location…"
        ) : candidate ? (
          <>
            <strong>
              {candidate.address ? "Detected location" : "Are you at the delivery address above?"}
            </strong>
            <p className="point-address">
              {candidate.address ??
                `Near ${candidate.point.latitude.toFixed(4)}, ${candidate.point.longitude.toFixed(4)} (address lookup unavailable)`}
            </p>
            {candidate.nearest && candidate.city && (
              <p className="point-note">
                Nearest delivery city: {candidate.city}
                {candidate.distanceKm !== null && ` (~${candidate.distanceKm} km`}
                {candidate.distanceKm !== null && candidate.rawCity
                  ? ` from ${candidate.rawCity})`
                  : candidate.distanceKm !== null
                    ? ")"
                    : ""}
                .
                {candidate.distanceKm !== null && candidate.distanceKm > 100
                  ? ` Because this is over 100 km away, ETAs will use ${candidate.city}’s city estimate.`
                  : candidate.distanceKm !== null && candidate.distanceKm >= 40
                    ? ` ETAs are estimated from ${candidate.city} restaurants.`
                    : ""}
              </p>
            )}
            <p>
              Accurate to about {candidate.accuracy} m.{" "}
              {candidate.address
                ? `Confirm to fill your address${candidate.city ? " and city" : ""} and save this location for delivery estimates.`
                : candidate.city
                  ? `Confirm to select ${candidate.city} and save this location for delivery estimates.`
                  : "Saving your profile will store this location for delivery estimates."}
            </p>
            {candidate.resolved && candidate.address && (
              <small className="point-attrib">Address lookup © OpenStreetMap contributors</small>
            )}
          </>
        ) : selected.kind === "confirmed" ? (
          "Location confirmed. Save your profile to use this point."
        ) : selected.kind === "saved" ? (
          "Using your saved delivery location."
        ) : hasSavedPoint || hadConfirmed ? (
          `City estimate selected${cityLabel}. Save your profile to apply.`
        ) : (
          `Using a city estimate${cityLabel}. At the delivery address? Use your location to fill it and get a more precise ETA.`
        )}
      </div>
      <div className="point-actions">
        {candidate ? (
          <button
            type="button"
            onClick={() => {
              onApply?.(candidate.address, candidate.city);
              setHadConfirmed(true);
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
