const BUDGET_HINTS = {
  low: "Low ≈ ₹500 or less for two",
  medium: "Medium ≈ ₹501–₹1,500 for two",
  high: "High ≈ more than ₹1,500 for two",
} as const;

export function budgetHint(budget: "low" | "medium" | "high"): string {
  return BUDGET_HINTS[budget];
}

export function formatCost(cost: number | null | undefined): string {
  if (cost === null || cost === undefined || Number.isNaN(cost)) {
    return "Price not available";
  }
  return `₹${cost.toLocaleString("en-IN")} for two`;
}

export function splitCuisines(cuisine: string | null | undefined): string[] {
  if (!cuisine) {
    return [];
  }
  return cuisine
    .split(",")
    .map((part) => part.trim())
    .filter(Boolean);
}

export function asStringList(value: unknown): string[] {
  if (!Array.isArray(value)) {
    return [];
  }
  return value.filter((item): item is string => typeof item === "string");
}

export function asNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

export function asBoolean(value: unknown): boolean {
  return value === true;
}
