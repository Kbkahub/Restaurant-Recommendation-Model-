import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AppShell } from "./components/AppShell";
import { PreferencePanel } from "./components/PreferencePanel";
import { ResultsPanel, type ResultsStatus } from "./components/ResultsPanel";
import { ApiError, getCuisines, getHealth, getLocations, postRecommendations } from "./lib/api";
import { asNumber, asStringList } from "./lib/format";
import { loadPrefs, savePrefs } from "./lib/storage";
import type { FormPrefs, RecommendationResponse } from "./types";

export default function App() {
  const [prefs, setPrefs] = useState<FormPrefs>(loadPrefs);
  const [locations, setLocations] = useState<string[]>([]);
  const [cuisines, setCuisines] = useState<string[]>([]);
  const [catalogsLoading, setCatalogsLoading] = useState(true);
  const [catalogsError, setCatalogsError] = useState<string | null>(null);
  const [status, setStatus] = useState<ResultsStatus>("idle");
  const [result, setResult] = useState<RecommendationResponse | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [locationError, setLocationError] = useState<string | null>(null);
  const [howOpen, setHowOpen] = useState(false);
  const [healthLabel, setHealthLabel] = useState("Connecting…");
  const [healthOk, setHealthOk] = useState<boolean | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    savePrefs(prefs);
  }, [prefs]);

  const loadCatalogs = useCallback(async () => {
    setCatalogsLoading(true);
    setCatalogsError(null);
    try {
      const [nextLocations, nextCuisines] = await Promise.all([getLocations(), getCuisines()]);
      setLocations(nextLocations);
      setCuisines(nextCuisines);
    } catch (error) {
      setCatalogsError(error instanceof Error ? error.message : "Could not load locations and cuisines.");
    } finally {
      setCatalogsLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadCatalogs();
    void getHealth()
      .then((health) => {
        setHealthOk(health.store_loaded);
        setHealthLabel(health.store_loaded ? "Ready" : "API starting");
      })
      .catch(() => {
        setHealthOk(false);
        setHealthLabel("API offline");
      });
  }, [loadCatalogs]);

  const metaFooter = useMemo(() => {
    if (!result) {
      return null;
    }
    const candidates = asNumber(result.metadata.candidates_considered);
    const filters = asStringList(result.metadata.filters_applied);
    const relaxed = asStringList(result.metadata.relaxed_filters);
    const parts: string[] = [];
    if (candidates !== null) {
      parts.push(`${candidates} candidates`);
    }
    if (filters.length > 0) {
      parts.push(`filters: ${filters.join(", ")}`);
    }
    if (relaxed.length > 0) {
      parts.push(`relaxed: ${relaxed.join(", ")}`);
    }
    return parts.length > 0 ? parts.join(" · ") : null;
  }, [result]);

  const submit = useCallback(async () => {
    const location = prefs.location.trim();
    if (!location) {
      setLocationError("Location is required");
      return;
    }
    if (prefs.minRating < 0 || prefs.minRating > 5) {
      return;
    }

    setLocationError(null);
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setStatus("loading");
    setErrorMessage(null);

    try {
      const extras = prefs.extras.trim();
      const data = await postRecommendations(
        {
          location,
          budget: prefs.budget,
          cuisine: prefs.cuisine.trim(),
          min_rating: prefs.minRating,
          additional_preferences: extras || null,
        },
        controller.signal,
      );
      setResult(data);
      setStatus(data.recommendations.length > 0 ? "success" : "empty");
      requestAnimationFrame(() => {
        document.getElementById("results-heading")?.focus();
      });
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        return;
      }
      setStatus("error");
      setErrorMessage(error instanceof ApiError ? error.message : "Something went wrong. Please try again.");
    }
  }, [prefs]);

  const step: 1 | 2 | 3 = status === "idle" ? 1 : status === "loading" || status === "error" ? 2 : 3;

  return (
    <AppShell
      step={step}
      healthLabel={healthLabel}
      healthOk={healthOk}
      howOpen={howOpen}
      onOpenHow={() => setHowOpen(true)}
      onCloseHow={() => setHowOpen(false)}
    >
      <PreferencePanel
        prefs={prefs}
        onChange={setPrefs}
        locations={locations}
        cuisines={cuisines}
        catalogsLoading={catalogsLoading}
        catalogsError={catalogsError}
        onRetryCatalogs={() => void loadCatalogs()}
        submitting={status === "loading"}
        locationError={locationError}
        metaFooter={metaFooter}
        onSubmit={() => void submit()}
      />
      <ResultsPanel status={status} result={result} errorMessage={errorMessage} onRetry={() => void submit()} />
    </AppShell>
  );
}
