import { Info } from "lucide-react";
import { asBoolean, asNumber, asStringList } from "../lib/format";
import type { RecommendationResponse } from "../types";
import { RecommendationCard } from "./RecommendationCard";
import { SkeletonCard } from "./SkeletonCard";
import { DegradedBanner, EmptyState, ErrorBanner, IdleState, RelaxedBanner } from "./StatusBanners";

export type ResultsStatus = "idle" | "loading" | "success" | "empty" | "error";

type Props = {
  status: ResultsStatus;
  result: RecommendationResponse | null;
  errorMessage: string | null;
  onRetry: () => void;
};

export function ResultsPanel({ status, result, errorMessage, onRetry }: Props) {
  const count = result?.recommendations.length ?? 0;
  const candidates = asNumber(result?.metadata.candidates_considered);
  const filters = asStringList(result?.metadata.filters_applied);
  const relaxed = asStringList(result?.metadata.relaxed_filters);
  const degraded = asBoolean(result?.metadata.degraded_mode);

  let liveText = "";
  if (status === "loading") {
    liveText = "Finding restaurants";
  } else if (status === "success") {
    liveText = `${count} restaurants found`;
  } else if (status === "empty") {
    liveText = "No restaurants found";
  } else if (status === "error") {
    liveText = "Recommendations failed";
  }

  return (
    <section className="flex min-w-0 flex-1 flex-col gap-8" aria-busy={status === "loading"}>
      <div className="flex items-end justify-between gap-4">
        <h2
          id="results-heading"
          tabIndex={-1}
          className="font-display text-2xl font-semibold text-ink outline-none"
        >
          AI picks for you
        </h2>
      </div>

      <div className="sr-only" aria-live="polite">
        {liveText}
      </div>

      {status === "idle" ? <IdleState /> : null}

      {status === "loading" ? (
        <div className="flex flex-col gap-4">
          {Array.from({ length: 4 }, (_, index) => (
            <SkeletonCard key={index} />
          ))}
        </div>
      ) : null}

      {status === "error" && errorMessage ? (
        <ErrorBanner message={errorMessage} onRetry={onRetry} />
      ) : null}

      {status === "empty" ? <EmptyState message={result?.message ?? null} /> : null}

      {status === "success" && result ? (
        <>
          {degraded ? <DegradedBanner /> : null}
          <RelaxedBanner filters={relaxed} />
          {result.summary ? (
            <blockquote className="rounded-[20px] border-l-4 border-accent bg-surface p-8 soft-shadow">
              <p className="font-display text-2xl font-medium italic text-ink md:text-[32px] md:leading-10">
                “{result.summary}”
              </p>
            </blockquote>
          ) : null}
          <div className="flex flex-col gap-4">
            {result.recommendations.map((item, index) => (
              <RecommendationCard key={`${item.restaurant.restaurant_id}-${item.rank}`} item={item} index={index} />
            ))}
          </div>
          <p className="mt-4 flex items-center justify-center gap-2 border-t border-outline/40 pb-12 pt-8 text-center text-xs text-taupe">
            <Info className="size-3.5" aria-hidden="true" />
            Grounded in Zomato data
            {candidates !== null ? ` · ${candidates} restaurants considered` : null}
            {` · AI ranked these ${count}.`}
            {filters.length > 0 ? ` Filters: ${filters.join(", ")}.` : null}
          </p>
        </>
      ) : null}
    </section>
  );
}
