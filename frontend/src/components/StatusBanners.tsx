import { AlertCircle, Info, UtensilsCrossed } from "lucide-react";

export function IdleState() {
  return (
    <div className="flex flex-col items-center rounded-[20px] border border-dashed border-outline bg-surface/70 px-8 py-16 text-center">
      <UtensilsCrossed className="mb-4 size-12 text-accent" aria-hidden="true" />
      <h3 className="font-display text-2xl font-semibold text-ink">Tell us where and what you’re craving.</h3>
      <p className="mt-2 max-w-md text-muted">
        Choose a location, set your budget and rating, then we’ll rank real restaurants and explain why they fit.
      </p>
    </div>
  );
}

export function EmptyState({ message }: { message: string | null }) {
  return (
    <div className="rounded-[20px] border border-outline/30 bg-surface p-8 text-center soft-shadow">
      <h3 className="font-display text-2xl font-semibold text-ink">No tables matched</h3>
      <p className="mt-2 text-muted">
        {message ?? "Try a different location, another cuisine, or a lower rating threshold."}
      </p>
    </div>
  );
}

export function ErrorBanner({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div role="alert" className="flex items-start gap-3 rounded-[20px] border border-danger/20 bg-danger-soft p-4">
      <AlertCircle className="mt-0.5 size-5 shrink-0 text-danger" aria-hidden="true" />
      <div className="flex-1">
        <p className="font-semibold text-ink">Couldn’t fetch recommendations</p>
        <p className="mt-1 text-sm text-muted">{message}</p>
        <button type="button" className="mt-3 text-sm font-semibold text-accent underline" onClick={onRetry}>
          Try again
        </button>
      </div>
    </div>
  );
}

export function DegradedBanner() {
  return (
    <div role="status" className="flex items-start gap-3 rounded-[20px] border border-gold/40 bg-paper p-4">
      <Info className="mt-0.5 size-5 shrink-0 text-gold" aria-hidden="true" />
      <p className="text-sm text-ink">
        <strong>AI ranking unavailable</strong> — showing top-rated matches from the filtered list.
      </p>
    </div>
  );
}

export function RelaxedBanner({ filters }: { filters: string[] }) {
  if (filters.length === 0) {
    return null;
  }
  return (
    <p className="text-sm text-muted">
      Few exact matches were found, so some filters were relaxed: {filters.join(", ")}.
    </p>
  );
}
