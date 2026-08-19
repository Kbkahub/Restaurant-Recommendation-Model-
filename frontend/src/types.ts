export type Budget = "low" | "medium" | "high";

export type UserPreferences = {
  location: string;
  budget: Budget;
  cuisine: string;
  min_rating: number;
  additional_preferences?: string | null;
};

export type Restaurant = {
  restaurant_id: string;
  name: string;
  location: string;
  cuisine: string;
  rating: number | null;
  cost_for_two: number | null;
  budget_band?: Budget | null;
  city?: string | null;
};

export type Recommendation = {
  restaurant: Restaurant;
  rank: number;
  explanation: string;
};

export type RecommendationResponse = {
  recommendations: Recommendation[];
  summary: string | null;
  metadata: Record<string, unknown>;
  message: string | null;
};

export type HealthResponse = {
  status: string;
  store_loaded: boolean;
  recommender_ready: boolean;
  restaurant_count: number;
  model: string | null;
};

export type FormPrefs = {
  location: string;
  cuisine: string;
  budget: Budget;
  minRating: number;
  extras: string;
};
