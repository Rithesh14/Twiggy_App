import { allergens, cities, diets, type Profile } from "@twiggy/contracts";
import { type SubmitEvent, useState } from "react";
import { useDeliveryLocation } from "./DeliveryLocation.tsx";

const dietLabels = {
  veg: "Vegetarian",
  nonveg: "Non-vegetarian",
  jain: "Jain",
  eggetarian: "Eggetarian",
};

export function ProfileForm({
  profile,
  onSave,
  busy,
}: {
  profile: Profile | null;
  onSave: (value: unknown) => void;
  busy: boolean;
}) {
  const [address, setAddress] = useState(profile?.address ?? "");
  const [city, setCity] = useState<string>(profile?.city ?? "");
  const location = useDeliveryLocation(profile?.locationSource === "address");
  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (location.waiting) return;
    const data = new FormData(event.currentTarget);
    const rawBudget = String(data.get("budget") ?? "").trim();
    onSave({
      ...(data.get("address") === address && data.get("city") === city
        ? location.fields
        : { use_city_estimate: true }),
      address: data.get("address"),
      city: data.get("city"),
      diet: data.get("diet"),
      allergens: data.getAll("allergens"),
      budget: rawBudget === "" ? null : Number(rawBudget),
    });
  }

  return (
    <form className="account-form" onSubmit={submit}>
      <fieldset disabled={busy}>
        <legend className="sr-only">Delivery preferences</legend>
        <label>
          Delivery address
          <input
            name="address"
            maxLength={400}
            required
            autoComplete="street-address"
            value={address}
            onChange={(e) => {
              setAddress(e.target.value);
              location.reset();
            }}
          />
        </label>
        <div className="profile-row">
          <label>
            City
            <select
              name="city"
              required
              value={city}
              onChange={(e) => {
                setCity(e.target.value);
                location.reset();
              }}
            >
              <option value="" disabled>
                Select a city
              </option>
              {cities.map((city) => (
                <option key={city}>{city}</option>
              ))}
            </select>
          </label>
          <label>
            Diet
            <select name="diet" required defaultValue={profile?.diet ?? ""}>
              <option value="" disabled>
                Select a diet
              </option>
              {diets.map((diet) => (
                <option value={diet} key={diet}>
                  {dietLabels[diet]}
                </option>
              ))}
            </select>
          </label>
        </div>
        {city && address.trim() ? (
          location.control
        ) : (
          <small className="field-hint">
            Enter your address and city to choose how delivery time is estimated.
          </small>
        )}
        {profile && (
          <small className="field-hint">
            Changing city, diet, allergens or budget clears your basket. Changing location
            recalculates delivery and resets chat.
          </small>
        )}
        <label>
          Default budget (₹, optional)
          <input
            name="budget"
            type="number"
            min={0}
            max={21474836.47}
            step="0.01"
            placeholder="No limit"
            defaultValue={profile?.budget ?? ""}
          />
        </label>
        <small className="field-hint">Leave blank for no budget limit.</small>
        <fieldset className="allergen-options">
          <legend>Allergens to avoid</legend>
          {allergens.map((allergen) => (
            <label key={allergen} className="inline-flex items-center gap-2">
              <input
                name="allergens"
                type="checkbox"
                value={allergen}
                defaultChecked={profile?.allergens.includes(allergen)}
              />
              {allergen.replace("_", " ")}
            </label>
          ))}
        </fieldset>
        <button className="account-primary" type="submit" disabled={location.waiting}>
          Save profile
        </button>
      </fieldset>
    </form>
  );
}
