import { Loader2, MapPin, Utensils } from "lucide-react";
import type { FormPrefs } from "../types";
import { BudgetPills } from "./BudgetPills";
import { RatingField } from "./RatingField";
import { SearchableSelect } from "./SearchableSelect";

const EXTRAS_MAX = 500;

type Props = {
  prefs: FormPrefs;
  onChange: (prefs: FormPrefs) => void;
  locations: string[];
  cuisines: string[];
  catalogsLoading: boolean;
  catalogsError: string | null;
  onRetryCatalogs: () => void;
  submitting: boolean;
  locationError: string | null;
  metaFooter: string | null;
  onSubmit: () => void;
};

export function PreferencePanel({
  prefs,
  onChange,
  locations,
  cuisines,
  catalogsLoading,
  catalogsError,
  onRetryCatalogs,
  submitting,
  locationError,
  metaFooter,
  onSubmit,
}: Props) {
  return (
    <aside className="w-full flex-shrink-0 md:w-[360px]">
      <form
        className="sticky top-32 flex max-h-[calc(100vh-9rem)] flex-col gap-6 overflow-y-auto rounded-[20px] border border-outline/50 bg-surface p-6 soft-shadow"
        onSubmit={(event) => {
          event.preventDefault();
          onSubmit();
        }}
      >
        <h2 className="font-display border-b border-outline/40 pb-4 text-2xl font-semibold text-ink">
          Find a table
        </h2>

        {catalogsError ? (
          <div className="rounded-lg bg-danger-soft px-3 py-2 text-sm text-danger">
            <p>{catalogsError}</p>
            <button type="button" className="mt-2 font-semibold underline" onClick={onRetryCatalogs}>
              Retry loading locations
            </button>
          </div>
        ) : null}

        <SearchableSelect
          label="Location"
          required
          value={prefs.location}
          onChange={(location) => onChange({ ...prefs, location })}
          options={locations}
          placeholder="City or locality"
          disabled={catalogsLoading || submitting}
          error={locationError ?? undefined}
          icon={<MapPin className="size-4" aria-hidden="true" />}
        />

        <SearchableSelect
          label="Cuisine"
          hint="Leave empty for any cuisine"
          value={prefs.cuisine}
          onChange={(cuisine) => onChange({ ...prefs, cuisine })}
          options={cuisines}
          placeholder="Any cuisine"
          disabled={catalogsLoading || submitting}
          icon={<Utensils className="size-4" aria-hidden="true" />}
        />

        <BudgetPills
          value={prefs.budget}
          disabled={submitting}
          onChange={(budget) => onChange({ ...prefs, budget })}
        />

        <RatingField
          value={prefs.minRating}
          disabled={submitting}
          onChange={(minRating) => onChange({ ...prefs, minRating })}
        />

        <div className="flex flex-col gap-2">
          <label htmlFor="extras" className="flex items-end justify-between font-sans text-sm font-semibold tracking-wider text-ink">
            Additional preferences
            <span className="font-normal tracking-normal text-taupe text-xs">
              {prefs.extras.length}/{EXTRAS_MAX}
            </span>
          </label>
          <textarea
            id="extras"
            rows={3}
            maxLength={EXTRAS_MAX}
            disabled={submitting}
            placeholder="family-friendly, outdoor seating, quiet"
            value={prefs.extras}
            onChange={(event) => onChange({ ...prefs, extras: event.target.value.slice(0, EXTRAS_MAX) })}
            className="resize-none rounded-lg border border-outline bg-surface p-3 text-base text-ink placeholder:text-taupe/80 focus:border-accent focus:ring-1 focus:ring-accent"
          />
        </div>

        <button
          type="submit"
          disabled={submitting}
          className="mt-2 flex min-h-11 w-full items-center justify-center gap-2 rounded-lg bg-accent py-3 font-sans text-sm font-bold tracking-wider text-white transition-opacity hover:opacity-90 disabled:opacity-70"
        >
          {submitting ? (
            <>
              <Loader2 className="size-4 animate-spin" aria-hidden="true" />
              Asking the chef…
            </>
          ) : (
            "Get recommendations"
          )}
        </button>

        {metaFooter ? (
          <p className="border-t border-outline/40 pt-4 text-center text-xs text-taupe">{metaFooter}</p>
        ) : null}
      </form>
    </aside>
  );
}
