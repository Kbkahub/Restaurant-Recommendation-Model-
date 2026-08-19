import { Sparkles } from "lucide-react";
import { useState } from "react";
import { formatCost, splitCuisines } from "../lib/format";
import type { Recommendation } from "../types";
import { StarRating } from "./RatingField";

type Props = {
  item: Recommendation;
  index: number;
};

export function RecommendationCard({ item, index }: Props) {
  const { restaurant, rank, explanation } = item;
  const long = explanation.length > 280;
  const [expanded, setExpanded] = useState(false);
  const shown = long && !expanded ? `${explanation.slice(0, 280).trim()}…` : explanation;
  const chips = splitCuisines(restaurant.cuisine);
  const featured = rank === 1;

  return (
    <article
      className="card-enter relative flex flex-col gap-4 rounded-[20px] border border-outline/20 bg-surface p-6 soft-shadow transition-colors hover:border-accent"
      style={{ animationDelay: `${index * 70}ms` }}
    >
      <div
        className={`absolute -left-3 -top-3 z-10 flex size-8 items-center justify-center rounded-full font-sans text-sm font-bold soft-shadow ${
          featured
            ? "bg-accent text-white"
            : "border border-outline bg-surface-high text-ink"
        }`}
        aria-label={`Rank ${rank}`}
      >
        #{rank}
      </div>

      <div>
        <h3 className="font-display mb-1 text-2xl font-semibold text-ink">
          {restaurant.name}{" "}
          <span className="font-sans text-base font-normal text-taupe">({restaurant.location})</span>
        </h3>
        <div className="flex flex-wrap items-center gap-2 text-xs text-taupe">
          {chips.map((chip) => (
            <span key={chip} className="rounded-full bg-paper px-3 py-1 text-taupe">
              {chip}
            </span>
          ))}
          {chips.length > 0 ? <span aria-hidden="true">•</span> : null}
          <StarRating value={restaurant.rating} />
          <span aria-hidden="true">•</span>
          <span className={restaurant.cost_for_two == null ? "italic" : undefined}>
            {formatCost(restaurant.cost_for_two)}
          </span>
        </div>
      </div>

      <div className={`rounded-lg p-4 ${featured ? "bg-surface-low" : "bg-surface-low"}`}>
        <div className="flex items-start gap-2">
          {featured ? <Sparkles className="mt-1 size-5 shrink-0 text-accent" aria-hidden="true" /> : null}
          <p className="text-base leading-relaxed text-muted">
            <strong className="font-semibold text-ink">Why this fits: </strong>
            {shown}
            {long ? (
              <button
                type="button"
                className="ml-1 font-semibold text-accent underline-offset-2 hover:underline"
                onClick={() => setExpanded((value) => !value)}
              >
                {expanded ? "Show less" : "Show more"}
              </button>
            ) : null}
          </p>
        </div>
      </div>
    </article>
  );
}
