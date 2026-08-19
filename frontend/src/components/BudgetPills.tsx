import type { Budget } from "../types";
import { budgetHint } from "../lib/format";

const OPTIONS: Budget[] = ["low", "medium", "high"];

type Props = {
  value: Budget;
  onChange: (value: Budget) => void;
  disabled?: boolean;
};

export function BudgetPills({ value, onChange, disabled }: Props) {
  return (
    <div className="flex flex-col gap-2">
      <span className="font-sans text-sm font-semibold tracking-wider text-ink">Budget</span>
      <div
        role="radiogroup"
        aria-label="Budget"
        className="flex overflow-hidden rounded-lg border border-outline"
      >
        {OPTIONS.map((option, index) => {
          const selected = option === value;
          return (
            <button
              key={option}
              type="button"
              role="radio"
              aria-checked={selected}
              disabled={disabled}
              onClick={() => onChange(option)}
              className={`min-h-11 flex-1 px-2 py-2 text-center text-xs font-semibold uppercase tracking-wider transition-colors disabled:opacity-60 ${
                index < OPTIONS.length - 1 ? "border-r border-outline" : ""
              } ${
                selected
                  ? "bg-accent/10 font-bold text-accent"
                  : "text-muted hover:bg-surface-high"
              }`}
            >
              {option}
            </button>
          );
        })}
      </div>
      <span className="text-xs text-taupe">{budgetHint(value)}</span>
    </div>
  );
}
