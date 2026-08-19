import type { FormPrefs } from "../types";

const KEY = "table-taste-prefs";

export const defaultPrefs: FormPrefs = {
  location: "",
  cuisine: "",
  budget: "medium",
  minRating: 3.5,
  extras: "",
};

export function loadPrefs(): FormPrefs {
  try {
    const raw = sessionStorage.getItem(KEY);
    if (!raw) {
      return defaultPrefs;
    }
    const parsed = JSON.parse(raw) as Partial<FormPrefs>;
    const budget =
      parsed.budget === "low" || parsed.budget === "high" || parsed.budget === "medium"
        ? parsed.budget
        : defaultPrefs.budget;
    const minRating =
      typeof parsed.minRating === "number" && parsed.minRating >= 0 && parsed.minRating <= 5
        ? parsed.minRating
        : defaultPrefs.minRating;
    return {
      location: typeof parsed.location === "string" ? parsed.location : "",
      cuisine: typeof parsed.cuisine === "string" ? parsed.cuisine : "",
      budget,
      minRating,
      extras: typeof parsed.extras === "string" ? parsed.extras.slice(0, 500) : "",
    };
  } catch {
    return defaultPrefs;
  }
}

export function savePrefs(prefs: FormPrefs): void {
  sessionStorage.setItem(KEY, JSON.stringify(prefs));
}
