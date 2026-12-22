import { allergens, cities, diets, type Profile } from "@twiggy/contracts";
import type { SubmitEvent } from "react";

export function ProfileForm({
  profile,
  onSave,
  busy,
}: {
  profile: Profile | null;
  onSave: (value: unknown) => void;
  busy: boolean;
}) {
  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    onSave({
      address: data.get("address"),
      city: data.get("city"),
      diet: data.get("diet"),
      allergens: data.getAll("allergens"),
      budget: Number(data.get("budget")),
      latitude: Number(data.get("latitude")),
      longitude: Number(data.get("longitude")),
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
            defaultValue={profile?.address ?? ""}
          />
        </label>
        <label>
          City
          <select name="city" required defaultValue={profile?.city ?? ""}>
            <option value="" disabled>
              Select a city
            </option>
            {cities.map((city) => (
              <option key={city}>{city}</option>
            ))}
          </select>
        </label>
        <div className="grid gap-3 sm:grid-cols-2">
          <label>
            Latitude
            <input
              name="latitude"
              type="number"
              min={-90}
              max={90}
              step="any"
              required
              defaultValue={profile?.latitude}
            />
          </label>
          <label>
            Longitude
            <input
              name="longitude"
              type="number"
              min={-180}
              max={180}
              step="any"
              required
              defaultValue={profile?.longitude}
            />
          </label>
        </div>
        <label>
          Diet
          <select name="diet" required defaultValue={profile?.diet ?? ""}>
            <option value="" disabled>
              Select a diet
            </option>
            {diets.map((diet) => (
              <option key={diet}>{diet}</option>
            ))}
          </select>
        </label>
        <label>
          Default budget (₹)
          <input
            name="budget"
            type="number"
            min={0}
            max={21474836.47}
            step="0.01"
            required
            defaultValue={profile?.budget}
          />
        </label>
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
        <button className="account-primary" type="submit">
          Save profile
        </button>
      </fieldset>
    </form>
  );
}
