import type { HealthResponse, RecommendationResponse, UserPreferences } from "../types";

const DEFAULT_BASE = "http://localhost:8000";

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function apiBase(): string {
  const raw = import.meta.env.VITE_API_BASE_URL;
  // Empty string: same-origin (Vite dev proxy only).
  if (raw === "") {
    return "";
  }
  if (typeof raw === "string" && raw.trim()) {
    return raw.trim().replace(/\/$/, "");
  }
  // Unset: local default in dev; production must set VITE_API_BASE_URL on Vercel.
  if (import.meta.env.PROD) {
    return "";
  }
  return DEFAULT_BASE;
}

function resolveUrl(path: string): string {
  const base = apiBase();
  if (import.meta.env.PROD && !base) {
    throw new ApiError(
      "API URL is not configured. On Vercel set VITE_API_BASE_URL to your Railway HTTPS URL, then Redeploy.",
      0,
    );
  }
  return `${base}${path}`;
}

function detailMessage(body: unknown, fallback: string): string {
  if (!body || typeof body !== "object") {
    return fallback;
  }
  const detail = (body as { detail?: unknown }).detail;
  if (typeof detail === "string" && detail.trim()) {
    return detail;
  }
  if (detail && typeof detail === "object" && "message" in detail) {
    const message = (detail as { message?: unknown }).message;
    if (typeof message === "string" && message.trim()) {
      return message;
    }
  }
  if (Array.isArray(detail) && detail[0] && typeof detail[0] === "object") {
    const first = detail[0] as { msg?: string };
    if (first.msg) {
      return first.msg;
    }
  }
  return fallback;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const url = resolveUrl(path);
  let response: Response;
  try {
    response = await fetch(url, {
      ...init,
      headers: {
        Accept: "application/json",
        ...(init?.body ? { "Content-Type": "application/json" } : {}),
        ...init?.headers,
      },
    });
  } catch {
    const target = apiBase() || "(same origin)";
    const message = import.meta.env.PROD
      ? `Cannot reach the recommendation API at ${target}. Check VITE_API_BASE_URL, Railway is online, and CORS_ORIGINS includes your Vercel domain.`
      : "Cannot reach the API. In a second terminal run: uvicorn src.api.app:app --reload --port 8000";
    throw new ApiError(message, 0);
  }

  const text = await response.text();
  let parsed: unknown = null;
  if (text) {
    try {
      parsed = JSON.parse(text) as unknown;
    } catch {
      parsed = null;
    }
  }

  if (!response.ok) {
    throw new ApiError(
      detailMessage(parsed, `Request failed (${response.status})`),
      response.status,
    );
  }

  return parsed as T;
}

export function getHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return request<HealthResponse>("/health", { signal });
}

export function getLocations(signal?: AbortSignal): Promise<string[]> {
  return request<string[]>("/locations", { signal });
}

export function getCuisines(signal?: AbortSignal): Promise<string[]> {
  return request<string[]>("/cuisines", { signal });
}

export function postRecommendations(
  prefs: UserPreferences,
  signal?: AbortSignal,
): Promise<RecommendationResponse> {
  return request<RecommendationResponse>("/recommendations", {
    method: "POST",
    body: JSON.stringify(prefs),
    signal,
  });
}
