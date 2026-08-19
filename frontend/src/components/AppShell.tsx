import { ArrowRight, UtensilsCrossed, X } from "lucide-react";
import { useEffect, useId, useRef, type ReactNode } from "react";

type Step = 1 | 2 | 3;

type Props = {
  step: Step;
  healthLabel: string;
  healthOk: boolean | null;
  howOpen: boolean;
  onOpenHow: () => void;
  onCloseHow: () => void;
  children: ReactNode;
};

const STEPS = [
  { n: 1 as const, label: "Filter" },
  { n: 2 as const, label: "Rank with AI" },
  { n: 3 as const, label: "Explain" },
];

export function AppShell({
  step,
  healthLabel,
  healthOk,
  howOpen,
  onOpenHow,
  onCloseHow,
  children,
}: Props) {
  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-50 border-b border-outline/30 bg-surface">
        <div className="mx-auto flex w-full max-w-[1120px] items-center justify-between px-5 py-4 md:px-16">
          <div className="flex items-center gap-4">
            <UtensilsCrossed className="size-8 text-accent" aria-hidden="true" />
            <div className="flex items-baseline gap-3">
              <span className="font-display text-2xl font-bold italic text-accent md:text-[32px] md:leading-10">
                Table & Taste
              </span>
              <span className="hidden font-sans text-base text-muted md:inline">
                Ranked from real restaurants, explained by AI
              </span>
            </div>
          </div>
          <div className="flex items-center gap-4 md:gap-6">
            <span
              className={`hidden rounded-full px-3 py-1 text-xs font-semibold sm:inline ${
                healthOk === true
                  ? "bg-success/10 text-success"
                  : healthOk === false
                    ? "bg-danger-soft text-danger"
                    : "bg-surface-mid text-taupe"
              }`}
            >
              {healthLabel}
            </span>
            <span className="hidden border-b-2 border-accent pb-1 font-sans text-sm font-bold tracking-wider text-accent md:inline">
              Discover
            </span>
            <button
              type="button"
              onClick={onOpenHow}
              className="font-sans text-sm font-semibold tracking-wider text-muted hover:text-accent"
            >
              How it works
            </button>
          </div>
        </div>
      </header>

      <div className="w-full border-b border-outline/30 bg-surface-mid py-3">
        <div className="mx-auto flex max-w-[1120px] items-center justify-center gap-4 px-5 font-sans text-xs font-semibold uppercase tracking-widest text-muted md:justify-start md:gap-12 md:px-16">
          {STEPS.map((item, index) => (
            <div key={item.n} className="flex items-center gap-4 md:gap-12">
              {index > 0 ? <ArrowRight className="size-3.5 text-outline" aria-hidden="true" /> : null}
              <div className={`flex items-center gap-2 ${step === item.n ? "font-bold text-accent" : ""}`}>
                <span
                  className={`flex size-5 items-center justify-center rounded-full text-[11px] ${
                    step === item.n
                      ? "bg-accent text-white"
                      : step > item.n
                        ? "border border-accent text-accent"
                        : "border border-outline text-outline-strong"
                  }`}
                >
                  {item.n}
                </span>
                <span className="hidden sm:inline">{item.label}</span>
              </div>
            </div>
          ))}
        </div>
      </div>

      <main className="mx-auto flex w-full max-w-[1120px] flex-grow flex-col gap-10 px-5 py-8 md:flex-row md:gap-16 md:px-16">
        {children}
      </main>

      {howOpen ? <HowItWorksDialog onClose={onCloseHow} /> : null}
    </div>
  );
}

function HowItWorksDialog({ onClose }: { onClose: () => void }) {
  const titleId = useId();
  const closeRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    closeRef.current?.focus();
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") {
        onClose();
      }
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center p-4">
      <button
        type="button"
        className="absolute inset-0 bg-paper/70 backdrop-blur-[20px]"
        aria-label="Close how it works"
        onClick={onClose}
      />
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className="relative max-w-lg rounded-[20px] border border-outline/40 bg-surface p-8 soft-shadow"
      >
        <button
          ref={closeRef}
          type="button"
          className="absolute right-4 top-4 text-taupe hover:text-ink"
          onClick={onClose}
          aria-label="Close"
        >
          <X className="size-5" />
        </button>
        <h2 id={titleId} className="font-display text-2xl font-semibold text-ink">
          How it works
        </h2>
        <ol className="mt-6 space-y-4 text-muted">
          <li>
            <strong className="text-ink">1. Filter</strong> — we narrow real Zomato restaurants by location,
            budget, cuisine, and rating.
          </li>
          <li>
            <strong className="text-ink">2. Rank with AI</strong> — Groq ranks only those candidates. Nothing is
            invented.
          </li>
          <li>
            <strong className="text-ink">3. Explain</strong> — each pick includes a short rationale tied to your
            preferences.
          </li>
        </ol>
      </div>
    </div>
  );
}
