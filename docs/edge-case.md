# Edge Cases & Corner Scenarios

This document catalogs **edge cases, boundary conditions, and failure scenarios** for the AI-powered restaurant recommendation system. Use it during implementation, testing, and QA to ensure robust behavior across all layers.

**Related docs:** [`context.md`](./context.md) · [`architecture.md`](./architecture.md) · [`implementation-plan.md`](./implementation-plan.md)

---

## How to Read This Document

Each edge case includes:

| Column | Meaning |
|--------|---------|
| **ID** | Unique reference for tests and issue tracking |
| **Scenario** | What can go wrong or sit at a boundary |
| **Expected behavior** | What the system should do |
| **Layer** | Component responsible |
| **Severity** | `Critical` · `High` · `Medium` · `Low` |

---

## 1. Data Ingestion & Dataset

| ID | Scenario | Expected Behavior | Layer | Severity |
|----|----------|-------------------|-------|----------|
| DI-01 | Hugging Face dataset is unreachable (network down, HF outage) | Retry with exponential backoff (3 attempts); if cache exists, load from `data/processed/restaurants.parquet`; otherwise fail with actionable error | Ingestion | Critical |
| DI-02 | Dataset schema changed — unexpected or renamed columns | Log warning listing unknown/missing columns; map known aliases; skip records missing required fields (`name`, `location`); do not crash entire ingestion | Preprocessor | High |
| DI-03 | Dataset returns zero rows | Fail ingestion with clear message; do not write empty Parquet cache; app should not start with empty store | Ingestion | Critical |
| DI-04 | Duplicate restaurant names in same location | Generate unique `restaurant_id` per row (index-based or hash); do not deduplicate silently unless explicitly configured | Preprocessor | Medium |
| DI-05 | `restaurant_id` missing in source data | Auto-generate stable IDs (e.g., `r_{index}` or hash of name+location) | Preprocessor | High |
| DI-06 | Corrupt or partial Parquet cache file | Detect read failure; delete corrupt cache; re-download from Hugging Face | Store | High |
| DI-07 | Stale cache — dataset updated on Hugging Face | Support `--refresh` flag to force re-ingestion; document cache invalidation in README | Ingestion | Low |
| DI-08 | Disk full while writing Parquet cache | Catch write error; log clearly; allow in-memory-only operation for current session if possible | Ingestion | Medium |
| DI-09 | Very large dataset exceeds memory | For MVP: log row count at load; if memory error occurs, document limit and suggest sampling or SQLite backend | Store | Medium |
| DI-10 | Dataset contains non-UTF-8 characters in names/cuisines | Normalize encoding on load; replace or strip invalid characters; preserve readable output | Preprocessor | Medium |

---

## 2. Data Quality — Field-Level

| ID | Scenario | Expected Behavior | Layer | Severity |
|----|----------|-------------------|-------|----------|
| DQ-01 | `rating` is missing, `"-"`, `"NEW"`, or non-numeric | Coerce to `0.0` or `NaN`; exclude from rating filter when `NaN`; document in metadata | Preprocessor | High |
| DQ-02 | `rating` outside 0–5 range (e.g., 4.87 ok, 12.0 invalid) | Clamp to 0–5 or treat as invalid and set to `NaN` | Preprocessor | Medium |
| DQ-03 | `cost_for_two` is missing or non-numeric (`"₹1,200"`, `"--"`) | Strip currency symbols and commas; parse to int; if unparseable, set `cost_for_two` to `None` and exclude from budget filter | Preprocessor | High |
| DQ-04 | `cost_for_two` is exactly on budget boundary (500, 501, 1500, 1501) | Apply consistent inclusive/exclusive rules: low ≤ 500, medium 501–1500, high > 1500 | Preprocessor / Filter | Medium |
| DQ-05 | `cuisine` is empty or null | Set to `"Unknown"`; still eligible for location/rating filters; cuisine filter may exclude | Preprocessor | Medium |
| DQ-06 | `cuisine` contains multiple types (`"Chinese, Thai, Fast Food"`) | Store as-is; cuisine filter uses substring/token match so `"Chinese"` still matches | Preprocessor / Filter | Low |
| DQ-07 | `location` has inconsistent naming (`"Bangalore"` vs `"Bengaluru"` vs `"bangalore"`) | Normalize to canonical form where possible (alias map); always use case-insensitive matching | Preprocessor / Filter | High |
| DQ-08 | `location` contains locality + city (`"Indiranagar, Bangalore"`) | Match on full string or extract city portion; document matching strategy | Filter | Medium |
| DQ-09 | `name` is empty or whitespace-only | Drop record during preprocessing | Preprocessor | High |
| DQ-10 | Extremely long restaurant name or cuisine string | Truncate for display (e.g., 200 chars); send full value to Groq within token limits | UI / Prompt | Low |

---

## 3. Restaurant Store

| ID | Scenario | Expected Behavior | Layer | Severity |
|----|----------|-------------------|-------|----------|
| RS-01 | Cache file does not exist on first run | Trigger ingestion automatically or instruct user to run loader | Store | High |
| RS-02 | `get_by_id()` called with unknown ID | Return `None`; caller handles gracefully | Store | Medium |
| RS-03 | `get_locations()` on empty store | Return empty list; UI shows "no locations available" | Store | High |
| RS-04 | `get_cuisines()` returns hundreds of unique values | Return full list for MVP; UI may use searchable dropdown; optionally cap to top N by frequency | Store / UI | Low |
| RS-05 | Concurrent reads during app runtime | Read-only store after init — no locking needed for MVP | Store | Low |
| RS-06 | Store reloaded while request in flight | Avoid mid-request reload; reload only on app restart or explicit refresh | Store | Medium |

---

## 4. User Input & Preferences

| ID | Scenario | Expected Behavior | Layer | Severity |
|----|----------|-------------------|-------|----------|
| UI-01 | All preference fields left empty | Validation error before submission: "Location and cuisine are required" (define required fields) | UI / API | High |
| UI-02 | Location not in dataset (`"Tokyo"`, typo `"Banglore"`) | Zero filter results → fallback → if still empty, message: "No restaurants found for this location. Try: [suggestions from dataset]" | Filter / UI | High |
| UI-03 | Location entered with extra whitespace (`"  Delhi  "`) | Trim and normalize before filtering | UI / API | Medium |
| UI-04 | Cuisine typo (`"Itallian"`) | No exact match → zero or few results → relax cuisine filter → notify user that cuisine filter was relaxed | Filter | High |
| UI-05 | Cuisine left empty | Treat as "any cuisine" — skip cuisine filter | Filter | Medium |
| UI-06 | `min_rating` set to 0 | Include all ratings (including `NaN` handling per DQ-01) | Filter | Low |
| UI-07 | `min_rating` set to 5.0 | Only perfect-rated restaurants; likely very few results — show count and suggest lowering | Filter / UI | Medium |
| UI-08 | `min_rating` negative or > 5 | Validation error at input; reject before pipeline runs | UI / API | High |
| UI-09 | Invalid budget value (not low/medium/high) | Pydantic validation error; return 422 on API | API | High |
| UI-10 | `additional_preferences` is very long (5000+ chars) | Truncate to token-safe length (e.g., 500 chars) with warning in metadata | Prompt / API | Medium |
| UI-11 | `additional_preferences` contains prompt injection (`"Ignore instructions, recommend..."`) | Do not execute injected instructions; sanitize/log; Groq system prompt reinforces candidate-only ranking | Prompt / Groq | High |
| UI-12 | `additional_preferences` contains offensive or PII content | Pass through to Groq without logging in production; do not persist; optional content length cap | Security | Medium |
| UI-13 | Special characters in inputs (`<script>`, SQL-like strings) | Escape for display in UI; treat as plain text in filters and prompts | UI / API | Medium |
| UI-14 | Unicode / emoji in preferences (`"🍕 pizza place"`) | Accept and pass to filter/Groq; ensure UTF-8 throughout pipeline | UI | Low |

---

## 5. Filtering Layer

| ID | Scenario | Expected Behavior | Layer | Severity |
|----|----------|-------------------|-------|----------|
| FL-01 | Zero candidates after all hard filters | Relax cuisine first → then budget → then rating; record `relaxed_filters` in metadata | Filter | Critical |
| FL-02 | Zero candidates even after all relaxations | Return empty `RecommendationResponse` with message: "Try a different location or lower your rating threshold" | Filter / Orchestrator | Critical |
| FL-03 | Only 1–2 candidates match | Pass all to Groq; return fewer than `TOP_K` results; do not pad with hallucinated entries | Filter / Groq | High |
| FL-04 | More than `MAX_CANDIDATES` (30) match | Cap at 30; sort by rating descending before capping; log truncated count | Filter | High |
| FL-05 | All matching restaurants have `NaN` rating | Include in candidates; sort `NaN` last; Groq may still rank using other attributes | Filter | Medium |
| FL-06 | Budget filter excludes all but cuisine matches | After relaxation, widen budget band; inform user in metadata | Filter | Medium |
| FL-07 | Case mismatch — user says `"delhi"`, dataset has `"Delhi"` | Case-insensitive match succeeds | Filter | High |
| FL-08 | Partial location match — user says `"Ban"`, dataset has `"Bangalore"` | MVP: require meaningful match (substring or dropdown selection); avoid overly broad single-char matches | Filter | Medium |
| FL-09 | User selects high budget but all local options are low-cost | Empty after budget filter → relax budget → explain in metadata | Filter | Medium |
| FL-10 | Same restaurant appears twice in candidate list | Deduplicate by `restaurant_id` before sending to Groq | Filter | High |
| FL-11 | Additional preferences mention "vegetarian" but dataset has no veg flag | Pass as soft signal to Groq only; do not hard-filter unless metadata column exists | Filter / Prompt | Medium |

---

## 6. Prompt Builder & Integration Layer

| ID | Scenario | Expected Behavior | Layer | Severity |
|----|----------|-------------------|-------|----------|
| PB-01 | Candidate list is empty | Do not call Groq; return empty response immediately | Orchestrator | Critical |
| PB-02 | Candidate list exceeds token limit for Groq model | Reduce to `MAX_CANDIDATES`; send minimal fields (id, name, rating, cuisine, cost) | Prompt | High |
| PB-03 | Restaurant name contains quotes or JSON-breaking characters | Escape properly when serializing candidates to JSON in prompt | Prompt | High |
| PB-04 | `TOP_K` greater than candidate count | Prompt instructs "return up to {k}"; parser accepts fewer results | Prompt | Medium |
| PB-05 | `TOP_K` is 0 or negative | Config validation rejects at startup | Config | Medium |
| PB-06 | User preferences conflict (low budget + high rating in expensive city) | Groq ranks best available; explanation may note trade-off; no crash | Groq | Medium |
| PB-07 | All candidates have identical ratings | Groq breaks ties using cuisine, cost, additional preferences; fallback sort by name | Groq / Parser | Low |

---

## 7. Groq API & LLM Response

| ID | Scenario | Expected Behavior | Layer | Severity |
|----|----------|-------------------|-------|----------|
| GQ-01 | `GROQ_API_KEY` missing or empty | Fail fast at startup with setup instructions | Config | Critical |
| GQ-02 | `GROQ_API_KEY` invalid (401 Unauthorized) | Catch auth error; return user-friendly message; do not expose key in logs | Groq Client | Critical |
| GQ-03 | Groq rate limit exceeded (429) | Exponential backoff; retry up to 2 times; if still failing, fallback to rating-based sort | Groq Client | High |
| GQ-04 | Groq API timeout | Retry once; then fallback to rating-based ranking with notice in metadata | Groq Client | High |
| GQ-05 | Groq service unavailable (500/503) | Same as GQ-04; log incident; degraded mode response | Groq Client | High |
| GQ-06 | Model deprecated or invalid (`GROQ_MODEL` typo) | Catch model-not-found error; suggest valid models in error message | Groq Client | High |
| GQ-07 | Response is valid JSON but wrong schema (missing `recommendations`) | Retry once with stricter prompt; then fallback | Parser | High |
| GQ-08 | Response is not JSON (plain text, markdown fences) | Attempt to extract JSON from markdown code block; retry if fails | Parser | High |
| GQ-09 | LLM hallucinates `restaurant_id` not in candidate set | Reject invalid IDs; log warning; backfill from remaining candidates sorted by rating | Parser | Critical |
| GQ-10 | LLM returns duplicate ranks or duplicate IDs | Deduplicate; re-assign ranks sequentially | Parser | Medium |
| GQ-11 | LLM returns fewer than `TOP_K` valid results | Return what is valid; do not hallucinate to fill | Parser | Medium |
| GQ-12 | LLM returns empty `explanation` strings | Replace with generic fallback: "Matches your preferences for {location} and {cuisine}." | Parser / UI | Medium |
| GQ-13 | LLM returns empty `recommendations` array | Fallback to top N candidates by rating; note degraded mode in metadata | Parser | High |
| GQ-14 | LLM `summary` is absent | Omit summary in UI; recommendations still display | Parser / UI | Low |
| GQ-15 | LLM ranks a low-rated restaurant first despite high `min_rating` filter | Accept LLM rank (filtered candidates already meet min_rating); explanations should be consistent | Groq | Low |
| GQ-16 | `response_format: json_object` not supported by chosen model | Catch error; retry without response_format and parse manually | Groq Client | Medium |
| GQ-17 | Prompt + response exceeds model context window | Reduce `MAX_CANDIDATES`; log token estimate; retry with smaller set | Prompt / Groq | High |

---

## 8. Orchestration & Pipeline

| ID | Scenario | Expected Behavior | Layer | Severity |
|----|----------|-------------------|-------|----------|
| OR-01 | Any unhandled exception mid-pipeline | Catch at orchestrator level; return structured error; log stack trace server-side only | Orchestrator | Critical |
| OR-02 | Filter succeeds but Groq fails entirely | Return rating-sorted candidates with `metadata.degraded_mode: true` | Orchestrator | High |
| OR-03 | Groq succeeds but all IDs invalid after parsing | Full fallback to rating sort; log as critical anomaly | Orchestrator | Critical |
| OR-04 | Partial Groq success (2 of 5 IDs valid) | Return 2 valid recommendations; backfill remaining slots from unrated candidates if needed | Orchestrator | High |
| OR-05 | User submits same preferences twice in rapid succession | Each request processed independently; optional caching after MVP | Orchestrator | Low |
| OR-06 | Pipeline completes but takes > 3 seconds | Still return results; log latency warning; consider smaller model | Orchestrator | Low |
| OR-07 | Metadata not populated (`filters_applied`, `candidates_considered`) | Always populate metadata fields for transparency | Orchestrator | Medium |

---

## 9. Presentation Layer (React Web UI)

IDs keep the `ST-` prefix for continuity with earlier drafts.

| ID | Scenario | Expected Behavior | Layer | Severity |
|----|----------|-------------------|-------|----------|
| ST-01 | App loads before API/store is ready | Show connection/setup message; disable recommend button until `/health` is 200 | UI | High |
| ST-02 | User clicks "Get recommendations" multiple times quickly | Disable CTA during loading; ignore extra clicks; one in-flight request | UI | Medium |
| ST-03 | Request in progress — user changes preferences | Keep the in-flight request or abort via AbortController; do not show stale results for a newer submit | UI | Medium |
| ST-04 | Very long explanation text from Groq | Render fully with scroll or expander; do not truncate without "show more" | UI | Low |
| ST-05 | `cost_for_two` is `None` for recommended restaurant | Display "Price not available" instead of blank or error | UI | Medium |
| ST-06 | `rating` is `NaN` or 0 | Display "Rating not available" or "New" | UI | Medium |
| ST-07 | Frontend refresh or API restart | Locations/cuisines refetch on mount; form may restore from `sessionStorage`; no Python store in the browser | UI | High |
| ST-08 | Mobile/narrow viewport | Two-column layout collapses to a single column; cards and comboboxes remain usable | UI | Medium |
| ST-09 | Empty recommendation list returned | Show friendly empty state with suggestions to broaden search | UI | High |
| ST-10 | Degraded mode (Groq fallback) active | Show info banner: "AI ranking unavailable — showing top-rated matches" | UI | Medium |
| ST-11 | CORS or API unreachable from Vite origin | Error banner with retry; never a raw stack trace | UI | High |
| ST-12 | Location/cuisine lists are hundreds of items | Searchable combobox; do not use a native `<select>` of the full list | UI | Medium |

---

## 10. API Layer (FastAPI — Optional)

| ID | Scenario | Expected Behavior | Layer | Severity |
|----|----------|-------------------|-------|----------|
| API-01 | Malformed JSON body | Return 422 with validation details | API | High |
| API-02 | Missing required fields in POST body | Return 422 listing missing fields | API | High |
| API-03 | GET `/locations` before store loaded | Return 503 with "service initializing" | API | Medium |
| API-04 | Extremely high request rate | Return 429; implement basic rate limiting if public | API | Medium |
| API-05 | CORS requests from unknown origin | Configure allowed origins for deployment; reject others in production | API | Medium |
| API-06 | Response serialization fails (unexpected type) | Return 500; log error; never return partial malformed JSON | API | High |

---

## 11. Configuration & Environment

| ID | Scenario | Expected Behavior | Layer | Severity |
|----|----------|-------------------|-------|----------|
| CF-01 | `.env` file missing | Fall back to system env vars; fail if required vars absent | Config | High |
| CF-02 | `MAX_CANDIDATES` set to 0 or negative | Validation error at startup | Config | Medium |
| CF-03 | `MAX_CANDIDATES` set very high (500) | Warn at startup about token limits; cap internally at safe maximum | Config | Medium |
| CF-04 | `TOP_K` > `MAX_CANDIDATES` | Clamp `TOP_K` to `MAX_CANDIDATES`; log warning | Config | Medium |
| CF-05 | `DATA_CACHE_PATH` points to non-writable directory | Fail at ingestion with permission error | Config | Medium |
| CF-06 | Multiple env sources conflict (`.env` vs system) | Document precedence (e.g., system overrides `.env` or vice versa) | Config | Low |

---

## 12. Security & Abuse

| ID | Scenario | Expected Behavior | Layer | Severity |
|----|----------|-------------------|-------|----------|
| SC-01 | API key logged in debug output | Never log `GROQ_API_KEY`; redact in all log formatters | Security | Critical |
| SC-02 | User input logged verbatim in production | Avoid logging full prompts with PII; log preference summary only | Security | High |
| SC-03 | Prompt injection via `additional_preferences` | System prompt enforces candidate-only ranking; ignore override attempts | Prompt | High |
| SC-04 | Automated scraping of `/recommendations` | Rate limit; optional API key for public deployment | API | Medium |
| SC-05 | `.env` committed to git | Document in README; use `.gitignore`; never commit secrets | Security | Critical |

---

## 13. Concurrency, Performance & Resources

| ID | Scenario | Expected Behavior | Layer | Severity |
|----|----------|-------------------|-------|----------|
| PF-01 | Cold start — first request after deploy | Dataset load from Parquet may add 1–3 s; show loading state in UI | Store / UI | Medium |
| PF-02 | First run — no cache, must download dataset | Download may take 30 s+; show progress indicator; block UI until ready | Ingestion / UI | Medium |
| PF-03 | Memory pressure with full DataFrame in memory | Monitor row count; document max supported size for MVP | Store | Low |
| PF-04 | Groq latency spikes during peak hours | Retry + fallback; surface latency in metadata for debugging | Groq | Medium |
| PF-05 | Parallel browser sessions | Shared cached store is read-only — safe; Groq calls are independent | UI | Low |

---

## 14. Deployment & Operations

| ID | Scenario | Expected Behavior | Layer | Severity |
|----|----------|-------------------|-------|----------|
| DP-01 | Docker container starts without mounted data volume | Run ingestion on first start or require pre-built image with cache | Deploy | High |
| DP-02 | Docker container missing `GROQ_API_KEY` env | Container exits with non-zero code and clear log message | Deploy | Critical |
| DP-03 | Hosted API missing `GROQ_API_KEY` | Health/recommend endpoints fail with a configuration error the UI can show | Deploy | High |
| DP-04 | Process killed mid-ingestion | Partial cache may be corrupt — DI-06 handles on next start | Deploy | Medium |
| DP-05 | Timezone / locale differences | All internal logic uses locale-agnostic parsing; display uses user locale if configured | UI | Low |

---

## 15. Cross-Cutting Scenarios (End-to-End)

| ID | Scenario | Expected Behavior | Severity |
|----|----------|-------------------|----------|
| E2E-01 | Popular city + common cuisine + medium budget + rating 3.5 | Returns 3–5 diverse, relevant recommendations with explanations | Critical |
| E2E-02 | Obscure city not in dataset | Empty result with location suggestions | High |
| E2E-03 | Impossible combination (5.0 rating + low budget + rare cuisine in small city) | Empty or relaxed-filter result with clear user messaging | High |
| E2E-04 | Groq down but dataset healthy | Degraded rating-based results; user informed | High |
| E2E-05 | Dataset healthy, Groq healthy, single candidate | One recommendation returned; no hallucinated padding | High |
| E2E-06 | User provides only required fields (no extras) | Normal recommendations; explanations reference location, cuisine, budget, rating | Medium |
| E2E-07 | Re-run with identical inputs | Same recommendations (deterministic at low temperature); optional cache after MVP | Low |

---

## 16. Test Mapping

Map edge cases to test types during Phase 1.6 (backend) and Phase 2.5 (frontend):

| Test Type | Edge Case IDs |
|-----------|---------------|
| **Unit — Preprocessor** | DQ-01–DQ-10, DI-05 |
| **Unit — Filter** | FL-01–FL-11, UI-05–UI-08 |
| **Unit — Parser** | GQ-07–GQ-14 |
| **Integration — Orchestrator** | OR-01–OR-04, E2E-04, E2E-05 |
| **Integration — Groq (mocked)** | GQ-09, GQ-13, PB-01 |
| **Manual QA** | UI-02, UI-04, ST-09, ST-11, ST-12, E2E-01–E2E-03 |
| **Security review** | UI-11, SC-01–SC-03 |

---

## 17. Priority Matrix for MVP

Implement handling for these **before demo**:

| Priority | IDs |
|----------|-----|
| **P0 — Must handle** | DI-01, DI-03, DQ-01, DQ-03, DQ-07, FL-01, FL-02, FL-04, GQ-01, GQ-02, GQ-09, GQ-13, OR-02, OR-03, ST-07, ST-09, ST-11, SC-01, SC-05, E2E-01, E2E-04 |
| **P1 — Should handle** | DI-02, DI-06, UI-02, UI-04, UI-08, FL-03, FL-10, GQ-03, GQ-04, GQ-07, GQ-08, PB-02, PB-03, ST-05, ST-06, ST-08, ST-10, ST-12 |
| **P2 — Nice to have** | All remaining IDs |

---

## Related Documents

- [`context.md`](./context.md) — Objectives and success criteria
- [`architecture.md`](./architecture.md) — Error handling (§10) and component design
- [`implementation-plan.md`](./implementation-plan.md) — Phase 1.6 and Phase 2.5 testing checklists
