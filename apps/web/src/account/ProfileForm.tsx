import { allergens, cities, diets, type Profile } from "@twiggy/contracts";
import type { SubmitEvent } from "react";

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
  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const rawBudget = String(data.get("budget") ?? "").trim();
    onSave({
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
            defaultValue={profile?.address ?? ""}
          />
        </label>
        <div className="profile-row">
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
        <small className="field-hint">
          Delivery time is estimated from your city. Changing your profile resets the chat and
          clears your basket.
        </small>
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
        <button className="account-primary" type="submit">
          Save profile
        </button>
      </fieldset>
    </form>
  );
}
