import { ChevronDown } from "lucide-react";
import {
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
  type ReactNode,
} from "react";

type Props = {
  id?: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: string[];
  placeholder?: string;
  hint?: string;
  required?: boolean;
  disabled?: boolean;
  error?: string;
  allowCustom?: boolean;
  icon?: ReactNode;
};

export function SearchableSelect({
  id,
  label,
  value,
  onChange,
  options,
  placeholder = "Search…",
  hint,
  required,
  disabled,
  error,
  allowCustom = true,
  icon,
}: Props) {
  const autoId = useId();
  const inputId = id ?? autoId;
  const listId = `${inputId}-list`;
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState(value);
  const [activeIndex, setActiveIndex] = useState(0);
  const rootRef = useRef<HTMLDivElement>(null);
  const listRef = useRef<HTMLUListElement>(null);

  useEffect(() => {
    setQuery(value);
  }, [value]);

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!needle) {
      return options.slice(0, 200);
    }
    return options.filter((option) => option.toLowerCase().includes(needle)).slice(0, 200);
  }, [options, query]);

  useEffect(() => {
    setActiveIndex(0);
  }, [query, open]);

  useEffect(() => {
    function onDocClick(event: MouseEvent) {
      if (!rootRef.current?.contains(event.target as Node)) {
        setOpen(false);
        if (!allowCustom) {
          setQuery(value);
        }
      }
    }
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, [allowCustom, value]);

  useEffect(() => {
    const el = listRef.current?.querySelector("[data-active='true']");
    el?.scrollIntoView({ block: "nearest" });
  }, [activeIndex, open]);

  function commit(next: string) {
    onChange(next);
    setQuery(next);
    setOpen(false);
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setOpen(true);
      setActiveIndex((index) => Math.min(index + 1, Math.max(filtered.length - 1, 0)));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setOpen(true);
      setActiveIndex((index) => Math.max(index - 1, 0));
    } else if (event.key === "Enter") {
      if (open && filtered[activeIndex]) {
        event.preventDefault();
        commit(filtered[activeIndex]);
      }
    } else if (event.key === "Escape") {
      setOpen(false);
      setQuery(value);
    }
  }

  return (
    <div ref={rootRef} className="flex flex-col gap-2">
      <label htmlFor={inputId} className="flex items-end justify-between font-sans text-sm font-semibold tracking-wider text-ink">
        <span>
          {label}
          {required ? <span className="text-accent"> *</span> : null}
        </span>
        {hint ? (
          <span className="font-normal normal-case tracking-normal text-taupe text-xs">{hint}</span>
        ) : null}
      </label>
      <div className="relative">
        {icon ? (
          <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-outline-strong">
            {icon}
          </span>
        ) : null}
        <input
          id={inputId}
          role="combobox"
          aria-expanded={open}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-invalid={Boolean(error)}
          aria-required={required}
          disabled={disabled}
          autoComplete="off"
          placeholder={placeholder}
          value={query}
          onChange={(event) => {
            setQuery(event.target.value);
            onChange(event.target.value);
            setOpen(true);
          }}
          onFocus={() => setOpen(true)}
          onKeyDown={onKeyDown}
          className={`w-full rounded-lg border bg-surface py-2.5 pr-10 text-base text-ink placeholder:text-taupe/80 focus:border-accent focus:ring-1 focus:ring-accent disabled:opacity-60 ${
            icon ? "pl-10" : "pl-4"
          } ${error ? "border-danger" : "border-outline"}`}
        />
        <ChevronDown className="pointer-events-none absolute right-3 top-1/2 size-4 -translate-y-1/2 text-outline-strong" />
        {open && !disabled ? (
          <ul
            id={listId}
            role="listbox"
            ref={listRef}
            className="absolute z-30 mt-1 max-h-60 w-full overflow-y-auto rounded-lg border border-outline bg-surface py-1 soft-shadow"
          >
            {filtered.length === 0 ? (
              <li className="px-3 py-2 text-sm text-taupe">No matches</li>
            ) : (
              filtered.map((option, index) => (
                <li
                  key={option}
                  role="option"
                  aria-selected={option === value}
                  data-active={index === activeIndex}
                  className={`cursor-pointer px-3 py-2 text-sm ${
                    index === activeIndex ? "bg-surface-mid text-accent-deep" : "text-ink hover:bg-paper"
                  }`}
                  onMouseEnter={() => setActiveIndex(index)}
                  onMouseDown={(event) => {
                    event.preventDefault();
                    commit(option);
                  }}
                >
                  {option}
                </li>
              ))
            )}
          </ul>
        ) : null}
      </div>
      {error ? <p className="text-xs text-danger">{error}</p> : null}
    </div>
  );
}
