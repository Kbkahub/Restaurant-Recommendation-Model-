import { Star } from "lucide-react";

type Props = {
  value: number;
  onChange: (value: number) => void;
  disabled?: boolean;
};

export function StarRating({ value }: { value: number | null }) {
  if (value === null || Number.isNaN(value) || value <= 0) {
    return <span className="italic text-taupe">Rating not available</span>;
  }

  return (
    <span className="inline-flex items-center gap-1 text-gold">
      {Array.from({ length: 5 }, (_, index) => {
        const filled = value >= index + 1;
        const half = !filled && value >= index + 0.5;
        return (
          <Star
            key={index}
            className="size-3.5"
            fill={filled || half ? "currentColor" : "none"}
            strokeWidth={filled || half ? 0 : 1.6}
            aria-hidden="true"
          />
        );
      })}
      <span className="ml-1 font-sans text-sm font-bold text-ink">{value.toFixed(1)}</span>
    </span>
  );
}

export function RatingField({ value, onChange, disabled }: Props) {
  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center justify-between">
        <label htmlFor="min-rating" className="font-sans text-sm font-semibold tracking-wider text-ink">
          Minimum rating
        </label>
        <span className="inline-flex items-center gap-1 text-gold">
          <span className="mr-1 font-sans text-sm font-semibold text-ink">{value.toFixed(1)}</span>
          <Star className="size-4" fill="currentColor" strokeWidth={0} aria-hidden="true" />
        </span>
      </div>
      <input
        id="min-rating"
        type="range"
        min={0}
        max={5}
        step={0.1}
        value={value}
        disabled={disabled}
        aria-valuemin={0}
        aria-valuemax={5}
        aria-valuenow={value}
        aria-valuetext={`${value.toFixed(1)} stars`}
        onChange={(event) => onChange(Number(event.target.value))}
      />
    </div>
  );
}
