# Implementation Plan: AI-Powered Restaurant Recommendation System

This document defines a **two-phase build plan** — **backend first, then a production-quality web frontend** — for the Zomato-inspired restaurant recommendation service. It is derived from [`context.md`](./context.md) and [`architecture.md`](./architecture.md).

---

## Overview

| Item | Detail |
|------|--------|
| **Goal** | Deliver a web application that filters real Zomato data and uses Groq to rank restaurants with human-readable explanations |
| **Backend stack** | Python 3.11+, pandas, Hugging Face `datasets`, Groq SDK, FastAPI, Pydantic v2 |
| **Frontend stack** | React 18 + TypeScript + Vite, Tailwind CSS, a small icon set (Lucide) |
| **Approach** | Phase 1 ships a complete, testable API. Phase 2 builds a first-class web UI on that API. The two tracks do not share a UI framework with the backend. |
| **Estimated timeline** | 10–14 working days for MVP (Phase 1 + Phase 2) |

### Why two phases

| Phase | Owns | Does not own |
|-------|------|----------------|
| **Phase 1 — Backend** | Dataset, filtering, Groq ranking, orchestration, REST API, CLI, backend tests | Visual design, browser UX |
| **Phase 2 — Frontend** | Web app, design system, preference form, result cards, loading/error/empty states | Dataset ingestion, Groq calls, ranking logic |

The frontend talks to the backend **only over HTTP**. Streamlit is **not** the product UI.

### Phase Map

```mermaid
flowchart LR
  subgraph P1[Phase 1 — Backend]
    B0[1.0 Setup] --> B1[1.1 Data]
    B1 --> B2[1.2 Filtering]
    B2 --> B3[1.3 Groq]
    B3 --> B4[1.4 Orchestration]
    B4 --> B5[1.5 REST API]
    B5 --> B6[1.6 Backend tests]
  end
  subgraph P2[Phase 2 — Frontend]
    F1[2.1 Scaffold and design system] --> F2[2.2 Preference experience]
    F2 --> F3[2.3 Results experience]
    F3 --> F4[2.4 Polish and accessibility]
    F4 --> F5[2.5 Frontend QA]
  end
  B5 -.->|API contract| F1
  B6 --> F2
```

Frontend scaffolding (2.1) may start as soon as the API contract in 1.5 is defined. Preference and results screens should wait until `/locations`, `/cuisines`, and `/recommendations` respond locally.

---

## Phase 1: Backend

**Goal:** A stable Python service that ingests Zomato data, filters candidates, ranks them with Groq, and exposes a REST API the web app can call.

**Depends on:** None (this is the first phase)

**Maps to:** `context.md` §1–4 · `architecture.md` §4.1–4.5, §6

---

### 1.0 Project Setup & Foundation

**Goal:** Repository structure, dependencies, configuration, and conventions.

**Depends on:** None

#### Tasks

- [x] Initialize project folder structure per `architecture.md` §8
- [x] Create `requirements.txt` with core dependencies:
  - `pandas`, `datasets`, `groq`, `python-dotenv`, `pydantic`, `fastapi`, `uvicorn`, `pytest`
- [x] Add `.env.example` with `GROQ_API_KEY`, `GROQ_MODEL`, `HF_DATASET_NAME`, `MAX_CANDIDATES`, `TOP_K`, `DATA_CACHE_PATH`
- [x] Implement `src/config.py` using Pydantic Settings or env-var loading
- [x] Create `data/processed/` directory (gitignored raw downloads if needed)
- [x] Add `.gitignore` (`.env`, `__pycache__`, `data/processed/*.parquet`, virtual env)
- [x] Write minimal `README.md` with setup steps and how to obtain a Groq API key

#### Deliverables

| Artifact | Location |
|----------|----------|
| Project scaffold | `src/`, `tests/`, `data/` |
| Config module | `src/config.py` |
| Environment template | `.env.example` |
| Dependency manifest | `requirements.txt` |

#### Exit Criteria

- Virtual environment installs without errors
- `python -c "from src.config import settings"` loads config from `.env`
- Missing `GROQ_API_KEY` produces a clear error message at config validation time

---

### 1.1 Data Ingestion & Restaurant Store

**Goal:** Load the Zomato Hugging Face dataset, normalize it, cache locally, and expose a queryable in-memory store.

**Depends on:** 1.0

**Maps to:** `context.md` §1 · `architecture.md` §4.1, §4.2

#### Tasks

- [x] Implement `src/ingestion/loader.py`
  - Download dataset from `ManikaSaini/zomato-restaurant-recommendation` via `datasets.load_dataset`
  - Handle download retries with backoff
- [x] Implement `src/ingestion/preprocessor.py`
  - Normalize column names to snake_case
  - Generate `restaurant_id` if not present in source data
  - Parse `rating` to float; handle missing/invalid values
  - Parse `cost_for_two` to numeric where possible
  - Assign budget band (`low` / `medium` / `high`) per architecture thresholds
  - Normalize `cuisine` and `location` strings (trim, case handling)
- [x] Persist processed output to `data/processed/restaurants.parquet`
- [x] Implement `src/store/restaurant_store.py`
  - Load from Parquet cache on init
  - Expose `get_all()`, `get_by_id()`, `get_locations()`, `get_cuisines()`
  - Skip re-download if cache exists (unless `--refresh` flag passed)
- [x] Add CLI or script entry to trigger ingestion manually: `python -m src.ingestion.loader --refresh`

#### Deliverables

| Artifact | Location |
|----------|----------|
| Dataset loader | `src/ingestion/loader.py` |
| Preprocessor | `src/ingestion/preprocessor.py` |
| Restaurant store | `src/store/restaurant_store.py` |
| Cached dataset | `data/processed/restaurants.parquet` |

#### Exit Criteria

- Dataset loads successfully from Hugging Face (or from cache on subsequent runs)
- Store returns non-empty lists of locations and cuisines
- Sample record contains: `restaurant_id`, `name`, `location`, `cuisine`, `rating`, `cost_for_two`
- Ingestion unit tests pass for column mapping and budget band assignment

#### Validation Commands

```bash
python -m src.ingestion.loader
python -c "from src.store.restaurant_store import RestaurantStore; s=RestaurantStore(); print(len(s.get_all()), s.get_locations()[:5])"
```

---

### 1.2 Domain Models & Filtering Layer

**Goal:** Typed domain models and structured filtering that narrows the dataset before Groq is called.

**Depends on:** 1.1

**Maps to:** `context.md` §2–3 · `architecture.md` §4.3, §5

#### Tasks

- [x] Implement domain models in `src/models/`:
  - `UserPreferences` (location, budget, cuisine, min_rating, additional_preferences)
  - `Restaurant`
  - `Recommendation`
  - `RecommendationResponse`
- [x] Use Pydantic v2 models for validation (preferred over plain dataclasses for API readiness)
- [x] Implement `src/filtering/filter_service.py`
  - Filter by location (case-insensitive)
  - Filter by cuisine (substring/token match)
  - Filter by `min_rating`
  - Filter by budget band mapped from `cost_for_two`
  - Cap output at `MAX_CANDIDATES` (default 30), sorted by rating descending
- [x] Implement fallback logic:
  - If zero results, relax cuisine filter first and record which filter was relaxed
  - Return metadata: `candidates_considered`, `filters_applied`, `relaxed_filters`
- [x] Pass `additional_preferences` through as metadata only (soft signal for Groq in 1.3)

#### Deliverables

| Artifact | Location |
|----------|----------|
| Preference model | `src/models/preferences.py` |
| Restaurant model | `src/models/restaurant.py` |
| Recommendation models | `src/models/recommendation.py` |
| Filter service | `src/filtering/filter_service.py` |

#### Exit Criteria

- Valid preferences return 1–30 candidates for common cities (e.g., Bangalore, Delhi)
- Overly strict preferences trigger fallback and still return results when data exists
- Empty dataset slice returns zero candidates with clear metadata (no crash)
- Filter unit tests cover location, cuisine, rating, budget, and fallback paths

#### Example Test Case

```python
prefs = UserPreferences(
    location="Bangalore",
    budget="medium",
    cuisine="Italian",
    min_rating=4.0,
)
candidates = filter_service.filter(prefs)
assert 0 < len(candidates) <= 30
```

---

### 1.3 Groq Integration Layer

**Goal:** Prompt builder, Groq client, and response parser that rank candidates and produce JSON explanations.

**Depends on:** 1.2

**Maps to:** `context.md` §3–4 · `architecture.md` §4.4, §4.5

#### Tasks

- [x] Implement `src/llm/prompt_builder.py`
  - System prompt: rank only from provided list, no hallucination, return JSON
  - User prompt: serialize preferences + candidate list (id, name, location, cuisine, rating, cost_for_two)
  - Enforce candidate cap in prompt payload
  - Request top `TOP_K` recommendations (default 5)
- [x] Implement `src/llm/groq_client.py`
  - Wrap official `groq` SDK
  - Read `GROQ_API_KEY` and `GROQ_MODEL` from config
  - Call `chat.completions.create` with `temperature=0.3` and `response_format={"type": "json_object"}`
  - Handle timeouts and rate limits with one retry + exponential backoff
- [x] Implement `src/llm/parser.py`
  - Parse JSON into `{ summary, recommendations: [{ restaurant_id, rank, explanation }] }`
  - Validate each `restaurant_id` against the candidate set
  - Strip hallucinated IDs; log warnings
  - On parse failure, retry once with stricter format instructions
  - Fallback: rating-sorted candidates if Groq fails twice
- [x] Enrich parsed output with full `Restaurant` fields from the store
- [x] Build `Recommendation` and `RecommendationResponse` objects

#### Deliverables

| Artifact | Location |
|----------|----------|
| Prompt builder | `src/llm/prompt_builder.py` |
| Groq client | `src/llm/groq_client.py` |
| Response parser | `src/llm/parser.py` |

#### Exit Criteria

- Groq returns valid JSON for a sample preference + candidate set
- Every recommendation maps to a real candidate `restaurant_id`
- Explanations are non-empty strings tied to user preferences
- Parser unit tests pass with valid JSON, malformed JSON, and hallucinated IDs
- Groq client can be mocked in tests (no live API required for CI)

---

### 1.4 Orchestration Pipeline

**Goal:** Wire all modules into a single end-to-end recommender callable from CLI or API.

**Depends on:** 1.3

**Maps to:** Full workflow in `context.md` · `architecture.md` §3, §4

#### Tasks

- [x] Implement `src/orchestration/recommender.py`
  - `Recommender.recommend(preferences: UserPreferences) -> RecommendationResponse`
  - Pipeline: filter → build prompt → call Groq → parse → enrich → return
- [x] Add structured logging at each stage:
  - Candidate count after filtering
  - Groq latency (ms)
  - Parse success/failure
  - Final recommendation count
- [x] Implement `src/main.py` CLI entry point using `typer` or `click`
  - Accept preferences as flags or interactive prompts
  - Print formatted recommendations to terminal
- [x] Handle error paths per `architecture.md` §10:
  - No candidates → user-friendly message
  - Groq failure → fallback ranking + notice in metadata
  - Missing API key → fail fast with setup instructions

#### Deliverables

| Artifact | Location |
|----------|----------|
| Orchestrator | `src/orchestration/recommender.py` |
| CLI entry point | `src/main.py` |

#### Exit Criteria

- CLI command produces 3–5 ranked recommendations with explanations in under 3 seconds (warm cache)
- Response includes: name, cuisine, rating, cost, explanation, optional summary
- Orchestrator integration test passes with mocked Groq client
- Logs show filter count and Groq latency for each request

#### Example CLI Usage

```bash
python -m src.main recommend \
  --location Bangalore \
  --budget medium \
  --cuisine Italian \
  --min-rating 4.0 \
  --extras "family-friendly"
```

---

### 1.5 REST API (required for the web app)

**Goal:** Expose the recommender as a FastAPI service that the Phase 2 frontend consumes. This is **required**, not optional.

**Depends on:** 1.4

**Maps to:** `architecture.md` §6

#### Tasks

- [x] Implement FastAPI app and routes in `src/api/`:
  - `GET /health` — store loaded, model configured
  - `GET /locations` — distinct cities/localities for the location combobox
  - `GET /cuisines` — distinct cuisines for the cuisine combobox
  - `POST /recommendations` — accept `UserPreferences`, return `RecommendationResponse`
- [x] Add Pydantic request/response schemas matching domain models
- [x] Wire API startup to load `RestaurantStore` once (lifespan handler)
- [x] Enable CORS for the Vite origin (`http://localhost:5173` in dev; configurable allowlist for deploy)
- [x] Add `VITE_API_BASE_URL` / `CORS_ORIGINS` to `.env.example` and config
- [x] Sanitize and validate inputs at the API boundary (trim strings, clamp `min_rating` 0–5, cap extra-preferences length)
- [x] Return structured errors the frontend can render:
  - `422` validation
  - `503` store not ready
  - `200` with `metadata.degraded_mode` when Groq falls back
  - empty `recommendations` with a user-facing `message` when nothing matches
- [x] Document the OpenAPI schema (FastAPI `/docs`) as the frontend contract

#### Deliverables

| Artifact | Location |
|----------|----------|
| FastAPI app | `src/api/app.py` (or `routes.py` + factory) |
| Route handlers | `src/api/routes.py` |
| Request/response schemas | `src/api/schemas.py` (if split from domain models) |

#### Exit Criteria

- `GET /health` returns 200 when the store is loaded
- `GET /locations` and `GET /cuisines` return non-empty JSON arrays
- `POST /recommendations` returns JSON matching the architecture example
- CORS allows the local Vite app to call the API
- `.env` secrets are never returned in responses

#### Example API Test

```bash
uvicorn src.api.app:app --reload --port 8000

curl http://localhost:8000/health
curl http://localhost:8000/locations | head

curl -X POST http://localhost:8000/recommendations \
  -H "Content-Type: application/json" \
  -d '{"location":"Bangalore","budget":"medium","cuisine":"Italian","min_rating":4.0}'
```

---

### 1.6 Backend Testing & Quality

**Goal:** Reliable coverage on core logic and the API contract.

**Depends on:** 1.5 (unit tests for earlier modules can run incrementally from 1.2 onward)

**Maps to:** `architecture.md` §14 · `context.md` Success Criteria · [`edge-case.md`](./edge-case.md)

#### Tasks

- [x] **Unit tests** (`tests/`)
  - `test_preprocessor.py` — column mapping, budget bands, rating parsing
  - `test_filter_service.py` — all filter combinations + fallback
  - `test_prompt_builder.py` — prompt contains preferences, capped candidates, JSON instructions
  - `test_parser.py` — valid JSON, invalid JSON, hallucinated IDs
- [x] **Integration tests**
  - `test_recommender.py` — end-to-end with mocked Groq client
  - `test_api.py` — `/health`, `/locations`, `/cuisines`, `/recommendations` with mocked orchestrator
- [x] **Fixtures**
  - Small CSV/JSON fixture with 10–20 sample restaurants for deterministic tests
- [ ] **Manual QA checklist** (run against live Groq via API):
  - [ ] Bangalore + Italian + medium budget → relevant results
  - [ ] Very high min_rating → fewer but valid results
  - [ ] Obscure location → empty or fallback message
  - [ ] Additional preferences reflected in explanations
  - [ ] No hallucinated restaurant names
- [x] Add `pytest` to local workflow

#### Deliverables

| Artifact | Location |
|----------|----------|
| Test suite | `tests/` |
| Test fixtures | `tests/fixtures/sample_restaurants.json` |

#### Exit Criteria

- All unit and integration tests pass: `pytest tests/ -v`
- Manual QA checklist completed with no critical failures
- Success criteria from `context.md` verified at the API layer:

| Success Criterion | Verified By |
|-------------------|-------------|
| Grounded in real dataset | Parser rejects unknown IDs |
| Preferences drive results | Filter + prompt tests |
| Explainable output | Manual QA + Groq smoke test |
| Complete output fields | API response inspection |

**Phase 1 is done** when the CLI and REST API both produce grounded, explained recommendations.

---

## Phase 2: Frontend (Web Application)

**Goal:** A polished, restaurant-discovery web app — not a Python dashboard. Users set preferences, wait with clear feedback, and read ranked recommendations that feel like a product, not a prototype.

**Depends on:** Phase 1.5 (API contract). Full screens depend on 1.5 running locally.

**Maps to:** `context.md` §2, §5 · `architecture.md` §4.6

### Product quality bar

The UI must meet all of the following. Streamlit or a single unstyled form does **not** pass.

| Bar | Requirement |
|-----|-------------|
| **Visual identity** | Dedicated restaurant-discovery look: warm paper/cream background, terracotta or coral accent, charcoal type, gold/amber for ratings. Distinct logo lockup and tagline in the header. |
| **Typography** | Pair an editorial display font (e.g. Fraunces or Playfair Display) with a clean body font (e.g. Source Sans 3 or Inter). Hierarchy: page title → section labels → card titles → meta → explanations. |
| **Layout** | Desktop: two-column (sticky preference panel + results). Mobile: stacked, full-width cards, no horizontal overflow. Max content width ~1120px, generous whitespace. |
| **Components** | Searchable comboboxes, segmented budget control, rating stars + slider, ranked result cards, skeleton loaders, empty/error/degraded banners — not native unstyled inputs only. |
| **Motion** | Subtle: skeleton shimmer while waiting, cards fade/slide in on success. No gratuitous animation. Respect `prefers-reduced-motion`. |
| **Accessibility** | Labels on every control, visible focus rings, keyboard-usable comboboxes, color is not the only rating signal, contrast ≥ WCAG AA. |
| **Trust** | Show that results come from real Zomato data: candidate count, filters applied, relaxed-filter notice, degraded-mode banner when Groq falls back. |

### Target layout

```text
┌──────────────────────────────────────────────────────────────────────┐
│  Header: mark + "Table & Taste" (or product name)    How it works    │
├────────────────────────────┬─────────────────────────────────────────┤
│  Find a table              │  AI picks for you                       │
│                            │  [summary banner]                       │
│  Location   [combobox]     │  ┌───────────────────────────────────┐  │
│  Cuisine    [combobox]     │  │ #1  Trattoria Milano              │  │
│  Budget     Low Medium High│  │     Italian · ★ 4.5 · ₹1,200      │  │
│  Min rating ★★★★☆  4.0     │  │     Why this fits: ...            │  │
│  Extras     [textarea]     │  └───────────────────────────────────┘  │
│  [ Get recommendations ]   │  ┌───────────────────────────────────┐  │
│                            │  │ #2  ...                           │  │
│  Filters applied · N cands │  └───────────────────────────────────┘  │
└────────────────────────────┴─────────────────────────────────────────┘
```

---

### 2.1 Scaffold, Design System & App Shell

**Goal:** Runnable Vite app with tokens, layout, and API client — no recommendation logic yet.

**Depends on:** API contract from 1.5 (base URL + CORS)

#### Tasks

- [x] Scaffold `frontend/` with Vite + React + TypeScript
- [x] Add Tailwind CSS with a custom theme:
  - Colors: `--bg`, `--surface`, `--ink`, `--muted`, `--accent`, `--accent-soft`, `--gold`, `--danger`, `--success`
  - Radius, shadow, and spacing scales used consistently
- [x] Load fonts (Google Fonts or `fontsource`) — one display, one body
- [x] Create `frontend/src/lib/api.ts`:
  - `getHealth()`, `getLocations()`, `getCuisines()`, `postRecommendations(prefs)`
  - Typed request/response interfaces matching the FastAPI schema
  - Base URL from `import.meta.env.VITE_API_BASE_URL`
- [x] Build `AppShell`: sticky header, wordmark, short tagline, main landmark
- [x] Add a compact “How it works” strip (Filter → Rank with AI → Explain) so the product feels intentional
- [x] Dev proxy or env: frontend on `:5173`, API on `:8000`
- [x] Add `frontend/.env.example` with `VITE_API_BASE_URL=http://localhost:8000`

#### Deliverables

| Artifact | Location |
|----------|----------|
| Vite app | `frontend/` |
| Design tokens | `frontend/src/index.css` / Tailwind config |
| API client | `frontend/src/lib/api.ts` |
| App shell | `frontend/src/components/AppShell.tsx` |

#### Exit Criteria

- `npm run dev` shows the branded shell against a cream page (not a default Vite template)
- Health check from the browser console or a small status pill hits `/health`
- Theme tokens are used; no one-off hex values scattered through components

---

### 2.2 Preference Experience

**Goal:** A form that is fast to fill, hard to submit wrongly, and pleasant on both desktop and phone.

**Depends on:** 2.1, live `/locations` and `/cuisines`

#### Tasks

- [x] Implement `PreferencePanel` as a sticky card on desktop
- [x] **Location** — searchable combobox populated from `GET /locations` (type to filter; hundreds of values must stay usable)
- [x] **Cuisine** — searchable combobox from `GET /cuisines`; empty cuisine means “any”
- [x] **Budget** — three-segment control (Low / Medium / High) with a one-line hint (e.g. what each band means in ₹)
- [x] **Minimum rating** — slider 0.0–5.0 with live star display; default ~3.5
- [x] **Additional preferences** — textarea with placeholder examples (`family-friendly, outdoor seating, quiet`) and a 500-character counter
- [x] Client validation before POST:
  - Location required
  - `min_rating` in 0–5
  - Disable submit while a request is in flight
- [x] Primary CTA: “Get recommendations” with a loading label (“Asking the chef…”) and spinner
- [x] Load locations/cuisines on mount; show skeleton or disabled comboboxes until lists arrive
- [x] Handle location/cuisine fetch failure with a retry control

#### Deliverables

| Artifact | Location |
|----------|----------|
| Preference panel | `frontend/src/components/PreferencePanel.tsx` |
| Combobox | `frontend/src/components/SearchableSelect.tsx` |
| Budget control | `frontend/src/components/BudgetPills.tsx` |
| Rating control | `frontend/src/components/RatingField.tsx` |

#### Exit Criteria

- User can pick Bangalore, Italian, medium, 4.0 stars, and extras without typing raw JSON
- Keyboard: tab through fields, type to search, Enter to submit
- Invalid submit never fires `/recommendations`
- Comboboxes remain usable with large location/cuisine lists

---

### 2.3 Results Experience

**Goal:** Ranked restaurants presented as editorial cards — name, cuisine, rating, cost, and AI rationale — plus the LLM summary.

**Depends on:** 2.2, live `POST /recommendations`

#### Tasks

- [x] Implement `ResultsPanel` with three visual states: idle, loading, populated
- [x] **Idle** — illustration or short copy: “Tell us where and what you’re craving.”
- [x] **Loading** — 3–5 skeleton cards with shimmer (not a blank page or a single spinner)
- [x] **Summary banner** — LLM `summary` in a pull-quote style when present
- [x] **Recommendation cards** (one per result):
  - Rank badge (1 / 2 / 3 with distinct treatment for the top pick)
  - Restaurant name as the card title
  - Cuisine as chips (split on comma)
  - Rating as stars + numeric value; “Rating not available” when missing
  - Cost as `₹1,200 for two`; “Price not available” when missing
  - AI explanation in a readable paragraph (expandable if very long)
- [x] Stagger card entrance (short, reduced-motion safe)
- [x] Footer meta: candidates considered, filters applied, relaxed filters
- [x] Empty list: friendly empty state + suggestions (try another location, lower rating) using API `message` when provided
- [x] Degraded mode: info banner — “AI ranking unavailable — showing top-rated matches”

#### Deliverables

| Artifact | Location |
|----------|----------|
| Results panel | `frontend/src/components/ResultsPanel.tsx` |
| Recommendation card | `frontend/src/components/RecommendationCard.tsx` |
| Empty / error / degraded | `frontend/src/components/StatusBanners.tsx` |
| Skeletons | `frontend/src/components/SkeletonCard.tsx` |

#### Exit Criteria

- A successful search shows 3–5 cards with every field from `context.md` §5
- Loading never looks broken; empty and Groq-fallback paths are explicit
- No raw JSON, stack traces, or unformatted `undefined` on screen

---

### 2.4 Polish, Responsiveness & Accessibility

**Goal:** The app feels finished on a laptop and a phone, and is usable with a keyboard and screen reader.

**Depends on:** 2.3

#### Tasks

- [x] Responsive layout: single column &lt; 768px; two columns from `md` up; preference panel not taller than the viewport on desktop (`overflow-y-auto`)
- [x] Touch: 44px minimum hit targets on budget pills and CTA
- [x] Error banner for network / 5xx / timeout with retry
- [x] Escape user-provided and LLM text on render (treat as text, not HTML)
- [x] Focus management: after results load, move focus to the results heading
- [x] `aria-busy` on results region while fetching; live region for “N restaurants found”
- [x] Favicon and page title (`Find restaurants · {product name}`)
- [x] Light visual QA pass: spacing rhythm, card shadows, no orphan labels
- [x] Optional: persist last preferences in `sessionStorage` so refresh does not wipe the form

#### Deliverables

- Polished pages under `frontend/src/` with no placeholder Lorem copy
- README section: run API + frontend together

#### Exit Criteria

- Usable at 375px and 1280px widths
- Keyboard-only path from form to results
- Contrast and labels checked against the quality bar above

---

### 2.5 Frontend QA

**Goal:** Verify the web app against success criteria and [`edge-case.md`](./edge-case.md) UI cases.

**Depends on:** 2.4

#### Tasks

- [ ] Manual QA (browser, live API + Groq):
  - [ ] Happy path: Bangalore + Italian + medium + 4.0 → cards + explanations
  - [ ] Empty location submit → validation, no request
  - [ ] Unknown location → empty state, not a crash
  - [ ] Rapid double-click CTA → only one in-flight request
  - [ ] Groq fallback → degraded banner + rating-sorted cards
  - [ ] Missing cost/rating → fallback copy, not blanks
  - [ ] Long explanation → readable, no layout break
  - [ ] Mobile width → stacked layout, no overflow
- [x] Smoke: TypeScript `tsc --noEmit` and production build `npm run build`
- [ ] Optional: a few React Testing Library tests for validation and empty/loading rendering

#### Deliverables

| Artifact | Location |
|----------|----------|
| Frontend app | `frontend/` (buildable) |
| Optional component tests | `frontend/src/**/*.test.tsx` |

#### Exit Criteria

- `npm run build` succeeds
- Manual QA checklist completed with no critical UI failures
- All `context.md` success criteria are visible in the browser

**Phase 2 is done** when a user can open the web app, set preferences, and receive explained recommendations without using the CLI.

---

## After MVP: Deploy & Extensions

These are **out of MVP scope**. Do them only after Phase 1 and Phase 2 exit criteria are met.

### Deploy

- [ ] `Dockerfile` for the FastAPI service (Python slim, port 8000, no secrets in the image)
- [ ] Serve the Vite `dist/` from the API (or a static host) with CORS/env for the public origin
- [ ] Document local and hosted run steps in `README.md`

### Extensions (from `architecture.md` §15)

- [ ] Response caching for identical preference + candidate hashes
- [ ] Multi-cuisine input (list instead of a single string)
- [ ] Rate-limit public API endpoints
- [ ] Optional semantic search via embeddings
- [ ] Optional query history for session refinement

---

## Implementation Order Summary

| Phase | Step | Name | Priority | Est. Effort |
|-------|------|------|----------|-------------|
| **1** | 1.0 | Project Setup | **Required** | 0.5 day |
| **1** | 1.1 | Data Ingestion & Store | **Required** | 1 day |
| **1** | 1.2 | Models & Filtering | **Required** | 1 day |
| **1** | 1.3 | Groq Integration | **Required** | 1.5 days |
| **1** | 1.4 | Orchestration | **Required** | 0.5 day |
| **1** | 1.5 | REST API | **Required** | 1–1.5 days |
| **1** | 1.6 | Backend Testing | **Required** | 1 day |
| **2** | 2.1 | Scaffold & Design System | **Required** | 1 day |
| **2** | 2.2 | Preference Experience | **Required** | 1.5 days |
| **2** | 2.3 | Results Experience | **Required** | 1.5 days |
| **2** | 2.4 | Polish & Accessibility | **Required** | 1 day |
| **2** | 2.5 | Frontend QA | **Required** | 0.5 day |
| — | — | Deploy & Extensions | Optional | Ongoing |

**MVP scope:** Phase 1 (backend + API) and Phase 2 (web UI).

---

## Dependency Graph

```text
Phase 1 — Backend
    1.0 Setup
        └── 1.1 Data
                └── 1.2 Filtering
                        └── 1.3 Groq
                                └── 1.4 Orchestration
                                        └── 1.5 REST API  ←── frontend contract
                                                └── 1.6 Backend tests

Phase 2 — Frontend
    1.5 API contract
        └── 2.1 Scaffold & design system
                └── 2.2 Preference experience
                        └── 2.3 Results experience
                                └── 2.4 Polish
                                        └── 2.5 Frontend QA
```

---

## Local Run (MVP)

Two processes:

```bash
# Terminal 1 — backend
uvicorn src.api.app:app --reload --port 8000

# Terminal 2 — frontend
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

---

## Risk Register

| Risk | Impact | Mitigation |
|------|--------|------------|
| Hugging Face dataset schema differs from docs | Ingestion fails | Inspect raw columns on first load; make preprocessor configurable |
| Groq rate limits during dev | Slow/failed requests | Cache dataset locally; mock Groq in tests; use `llama-3.1-8b-instant` for dev |
| LLM hallucinates restaurant IDs | Wrong recommendations | Parser validates IDs; fallback to rating sort |
| Empty filter results for valid cities | Poor UX | Relax cuisine filter; empty state with suggestions |
| Missing or invalid ratings in dataset | Filter skew | Default missing ratings to 0; document behavior |
| CORS / mixed localhost ports | Frontend cannot call API | Document `VITE_API_BASE_URL` and FastAPI `CORS_ORIGINS` |
| Large location/cuisine lists | Unusable dropdowns | Searchable combobox, not a raw `<select>` |
| Frontend ships before API is stable | Rework | Freeze OpenAPI shapes in 1.5 before building 2.2–2.3 |

---

## Definition of Done (MVP)

The MVP is complete when all of the following are true:

1. Zomato dataset is ingested from Hugging Face and cached locally
2. FastAPI serves health, locations, cuisines, and recommendations
3. User can submit location, budget, cuisine, min rating, and extra preferences **in the web app**
4. System filters candidates structurally before calling Groq
5. Groq ranks restaurants and returns personalized explanations
6. The web UI displays name, cuisine, rating, cost, and AI rationale on ranked cards
7. Recommendations are grounded — no hallucinated restaurants
8. Core backend modules have passing unit tests; orchestrator and API have integration tests with mocked Groq
9. The UI meets the Phase 2 quality bar (layout, states, accessibility, no Streamlit)
10. README documents setup, env vars, and how to run **API + frontend**

---

## Related Documents

- [`context.md`](./context.md) — Objectives, workflow, success criteria
- [`architecture.md`](./architecture.md) — Component design, Groq integration, project structure
- [`edge-case.md`](./edge-case.md) — UI and API failure cases
- [`problemStatement.txt`](./problemStatement.txt) — Original requirements
