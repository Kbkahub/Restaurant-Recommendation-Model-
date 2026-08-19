# Architecture: AI-Powered Restaurant Recommendation System

This document describes the technical architecture for the Zomato-inspired restaurant recommendation service defined in [`context.md`](./context.md). The design combines structured filtering over a real-world dataset with LLM-based ranking and natural-language explanations.

---

## 1. Architectural Goals

| Goal | Description |
|------|-------------|
| **Grounded recommendations** | Every suggestion must map to a real restaurant record from the Zomato Hugging Face dataset |
| **Preference-driven** | Location, budget, cuisine, rating, and free-text preferences drive candidate selection |
| **Explainable output** | The LLM provides human-readable rationale for each recommendation |
| **Separation of concerns** | Data ingestion, filtering, LLM reasoning, and presentation are isolated modules |
| **Extensibility** | Swap UI frameworks or storage backends without rewriting core logic; LLM layer is abstracted behind a Groq client |

---

## 2. High-Level Architecture

The system follows a **pipeline architecture** with five logical layers that mirror the workflow in `context.md`:

```
┌─────────────────────────────────────────────────────────────────────────┐
│                    Presentation Layer (React web app)                   │
│         Browser UI — collects preferences, displays ranked results      │
└─────────────────────────────────┬───────────────────────────────────────┘
                                  │ UserPreferences / RecommendationResponse
                                  ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                      Application / Orchestration Layer                  │
│         Coordinates workflow: filter → prompt → Groq → format output     │
└─────────────────────────────────┬───────────────────────────────────────┘
                                  │
          ┌───────────────────────┼───────────────────────┐
          ▼                       ▼                       ▼
┌──────────────────┐  ┌──────────────────┐  ┌──────────────────────────┐
│  Data Ingestion  │  │ Filtering Layer  │  │   Recommendation Engine  │
│  (Hugging Face)  │  │ (Structured SQL/ │  │ (Groq LLM + Prompt Builder) │
│                  │  │  Pandas filters) │  │                          │
└────────┬─────────┘  └────────┬─────────┘  └────────────┬─────────────┘
         │                     │                          │
         └─────────────────────┴──────────────────────────┘
                               │
                               ▼
                    ┌──────────────────────┐
                    │   Restaurant Store   │
                    │ (in-memory / cache)  │
                    └──────────────────────┘
```

### Layer Responsibilities

| Layer | Responsibility |
|-------|----------------|
| **Presentation** | React web app: branded forms, validation, ranked result cards |
| **Orchestration** | Execute the end-to-end recommendation pipeline |
| **Data Ingestion** | Download, parse, normalize, and cache the Zomato dataset |
| **Filtering** | Reduce the full dataset to a relevant candidate set |
| **Recommendation Engine** | Build prompts, call Groq, parse structured responses |
| **Restaurant Store** | Hold normalized restaurant records for fast lookup and filtering |

---

## 3. End-to-End Data Flow

```mermaid
sequenceDiagram
    participant User
    participant UI as Presentation Layer
    participant App as Orchestrator
    participant Filter as Filtering Layer
    participant Store as Restaurant Store
    participant Prompt as Prompt Builder
    participant Groq as Groq API

    User->>UI: Enter preferences (location, budget, cuisine, rating, extras)
    UI->>App: UserPreferences payload
    App->>Filter: Apply structured filters
    Filter->>Store: Query normalized records
    Store-->>Filter: Candidate restaurants (top N)
    Filter-->>App: Filtered candidate list
    App->>Prompt: Build ranking prompt from candidates + preferences
    Prompt-->>App: Formatted prompt
    App->>Groq: Send prompt (with JSON schema instructions)
    Groq-->>App: Ranked recommendations + explanations
    App->>App: Validate & map LLM output to restaurant IDs
    App-->>UI: RecommendationResponse
    UI-->>User: Display name, cuisine, rating, cost, explanation
```

### Pipeline Stages

1. **Load** — On startup (or first request), ingest the Hugging Face dataset into a normalized in-memory or cached representation.
2. **Filter** — Apply hard constraints (location, min rating, cuisine, budget band) to produce 20–50 candidates.
3. **Prompt** — Serialize candidates and user preferences into a structured LLM prompt.
4. **Rank & Explain** — LLM returns an ordered list with per-restaurant rationale.
5. **Validate** — Ensure every recommended restaurant ID exists in the filtered set (prevents hallucination).
6. **Render** — Format and display the top K results (typically 3–5).

---

## 4. Component Design

### 4.1 Data Ingestion Module

**Purpose:** Load and preprocess the Zomato dataset from Hugging Face.

| Aspect | Detail |
|--------|--------|
| **Source** | `ManikaSaini/zomato-restaurant-recommendation` on Hugging Face |
| **Loader** | `datasets` library (`load_dataset`) or direct CSV/Parquet download |
| **Preprocessing** | Normalize column names, parse cuisines, map cost to budget bands, coerce ratings to float |
| **Caching** | Persist processed data locally (e.g., `data/processed/restaurants.parquet`) to avoid re-downloading |
| **Startup** | Load cache on app init; refresh optionally via CLI flag or scheduled job |

**Extracted fields (minimum):**

```text
restaurant_id    — unique identifier (generated if absent)
name             — restaurant name
location         — city / locality
cuisine          — primary or list of cuisines
cost_for_two     — numeric or categorical cost indicator
rating           — aggregate rating (float)
```

**Optional metadata:** address, votes, dish flags, online order, book table, etc.

---

### 4.2 Restaurant Store

**Purpose:** Provide fast, queryable access to normalized restaurant records.

| Option | Use Case |
|--------|----------|
| **In-memory DataFrame / list** | Simplest; suitable for demo and dataset sizes typical of Zomato samples |
| **SQLite** | Persistent local cache with indexed queries on location and cuisine |
| **Parquet + DuckDB** | Analytical filtering without a full database server |

**Recommended for MVP:** In-memory Pandas DataFrame loaded from a cached Parquet file.

---

### 4.3 Filtering Layer

**Purpose:** Narrow the dataset before Groq invocation to reduce token cost and improve relevance.

**Filter rules:**

| User Input | Filter Logic |
|------------|--------------|
| Location | Case-insensitive match on city/locality column |
| Cuisine | Substring or token match against cuisine field |
| Minimum rating | `rating >= min_rating` |
| Budget (low / medium / high) | Map `cost_for_two` ranges to bands, e.g. low ≤ 500, medium 501–1500, high > 1500 |
| Additional preferences | Keyword match on metadata or passed as soft signals to Groq only |

**Output:** Ordered list of candidate `Restaurant` objects (cap at `MAX_CANDIDATES`, e.g. 30).

**Fallback behavior:**

- If zero candidates match all hard filters, relax the least critical constraint (e.g., cuisine) and notify the user.
- If still empty, return a friendly message suggesting broader preferences.

---

### 4.4 Integration Layer (Prompt Builder)

**Purpose:** Bridge structured data and Groq by constructing a deterministic, parseable prompt.

**Prompt structure:**

```text
System:
  You are a restaurant recommendation assistant. Rank ONLY from the provided
  restaurant list. Do not invent restaurants. Return valid JSON.

User:
  Preferences:
    - Location: {location}
    - Budget: {budget}
    - Cuisine: {cuisine}
    - Minimum rating: {min_rating}
    - Additional: {extras}

  Candidates:
    [{ id, name, location, cuisine, rating, cost_for_two }, ...]

  Task:
    Return top {k} restaurants as JSON:
    {
      "summary": "...",
      "recommendations": [
        {
          "restaurant_id": "...",
          "rank": 1,
          "explanation": "..."
        }
      ]
    }
```

**Design principles:**

- Include only filtered candidates — never the full dataset
- Require JSON output for reliable parsing
- Instruct the model not to hallucinate restaurants outside the candidate list
- Keep token count bounded via `MAX_CANDIDATES`

---

### 4.5 Recommendation Engine (Groq)

**Purpose:** Rank candidates and generate personalized explanations using [Groq](https://groq.com/) inference.

| Aspect | Detail |
|--------|--------|
| **Input** | Prompt from Integration Layer |
| **Output** | Parsed JSON: ranked list + optional summary |
| **Provider** | **Groq** — fast hosted inference for open-weight models |
| **Client** | Official `groq` Python SDK (`Groq` client) |
| **Default model** | `llama-3.3-70b-versatile` (configurable via `GROQ_MODEL`) |
| **Alternatives on Groq** | `llama-3.1-8b-instant` (lower latency), `mixtral-8x7b-32768` |
| **Temperature** | Low (0.2–0.4) for consistent ranking |
| **Retry** | On malformed JSON, retry once with a stricter format reminder |

**Groq client usage (conceptual):**

```python
from groq import Groq

client = Groq(api_key=os.environ["GROQ_API_KEY"])
response = client.chat.completions.create(
    model=os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile"),
    messages=[
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ],
    temperature=0.3,
    response_format={"type": "json_object"},
)
```

**Post-processing:**

1. Parse JSON response
2. Verify each `restaurant_id` exists in the candidate set
3. Drop invalid entries; backfill from remaining candidates if needed
4. Enrich with full restaurant fields (name, cuisine, rating, cost) from the store
5. Attach LLM explanation to each record

---

### 4.6 Presentation Layer

**Purpose:** Collect user input and display recommendations in a **web application**.

The product UI is a **React + TypeScript + Vite** SPA. It talks to the FastAPI backend over HTTP. Streamlit is not used. A Python CLI remains for development and debugging only.

| Surface | Stack | Role |
|---------|-------|------|
| **Web app (product)** | React 18, TypeScript, Vite, Tailwind CSS | Preference form, ranked cards, loading/empty/error states |
| **API** | FastAPI | Contract the web app consumes (`/health`, `/locations`, `/cuisines`, `/recommendations`) |
| **CLI** | Python `click` / `typer` | Local testing, not the user-facing product |

**Quality bar:** restaurant-discovery aesthetic (warm paper background, terracotta accent, editorial type), searchable comboboxes for location/cuisine, skeleton loaders, ranked result cards, and WCAG AA contrast. See [`implementation-plan.md`](./implementation-plan.md) Phase 2.

**Input form fields:**

- Location (searchable combobox populated from `GET /locations`)
- Budget (segmented control: low / medium / high)
- Cuisine (searchable combobox from `GET /cuisines`; empty = any)
- Minimum rating (slider with star display, 0.0–5.0)
- Additional preferences (free text, length-capped)

**Output card per recommendation:**

- Rank badge
- Restaurant name
- Cuisine chips
- Rating (stars + numeric, or “not available”)
- Estimated cost (₹ for two, or “not available”)
- AI-generated explanation
- Optional: overall summary from LLM
- Metadata: candidates considered, filters applied, degraded-mode banner if Groq fell back

---

## 5. Domain Models

### UserPreferences

```python
@dataclass
class UserPreferences:
    location: str
    budget: Literal["low", "medium", "high"]
    cuisine: str
    min_rating: float
    additional_preferences: str | None = None
```

### Restaurant

```python
@dataclass
class Restaurant:
    restaurant_id: str
    name: str
    location: str
    cuisine: str
    rating: float
    cost_for_two: int | str
```

### Recommendation

```python
@dataclass
class Recommendation:
    restaurant: Restaurant
    rank: int
    explanation: str
```

### RecommendationResponse

```python
@dataclass
class RecommendationResponse:
    recommendations: list[Recommendation]
    summary: str | None = None
    metadata: dict  # e.g. candidates_considered, filters_applied
```

---

## 6. API Design

The web UI is decoupled from core logic. FastAPI is the **required** backend for Phase 2:

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/health` | Service health check |
| `GET` | `/locations` | Distinct cities/localities from dataset |
| `GET` | `/cuisines` | Distinct cuisines for dropdown population |
| `POST` | `/recommendations` | Accept `UserPreferences`, return `RecommendationResponse` |

**Example request:**

```json
{
  "location": "Bangalore",
  "budget": "medium",
  "cuisine": "Italian",
  "min_rating": 4.0,
  "additional_preferences": "family-friendly, outdoor seating"
}
```

**Example response:**

```json
{
  "summary": "These Italian spots in Bangalore balance quality and mid-range pricing.",
  "recommendations": [
    {
      "rank": 1,
      "restaurant": {
        "restaurant_id": "r_1042",
        "name": "Trattoria Milano",
        "location": "Bangalore",
        "cuisine": "Italian, Pizza",
        "rating": 4.5,
        "cost_for_two": 1200
      },
      "explanation": "Highly rated Italian restaurant within your medium budget, suitable for families."
    }
  ],
  "metadata": {
    "candidates_considered": 24,
    "filters_applied": ["location", "cuisine", "rating", "budget"]
  }
}
```

---

## 7. Recommended Technology Stack

| Concern | Recommended Choice | Alternatives |
|---------|-------------------|--------------|
| Language | Python 3.11+ | — |
| Dataset loading | `datasets`, `pandas` | Direct CSV |
| Filtering | `pandas` | DuckDB, SQLite |
| LLM | **Groq** via `groq` Python SDK | — |
| Web UI | **React 18 + TypeScript + Vite + Tailwind** | — |
| API server | **FastAPI** (required for the web app) | Flask |
| Config / secrets | `python-dotenv`, env vars | Pydantic Settings |
| Validation | Pydantic v2 | dataclasses |
| Testing | `pytest` | unittest |

---

## 8. Project Structure

```text
recommendation-project/
├── docs/
│   ├── context.md
│   ├── architecture.md
│   ├── implementation-plan.md
│   ├── edge-case.md
│   └── problemStatement.txt
├── data/
│   └── processed/              # Cached normalized dataset
├── src/
│   ├── __init__.py
│   ├── main.py                 # Entry point (CLI or app launcher)
│   ├── config.py               # Environment and constants
│   ├── models/
│   │   ├── preferences.py
│   │   ├── restaurant.py
│   │   └── recommendation.py
│   ├── ingestion/
│   │   ├── loader.py           # Hugging Face download
│   │   └── preprocessor.py     # Normalize fields, budget bands
│   ├── store/
│   │   └── restaurant_store.py # Query interface
│   ├── filtering/
│   │   └── filter_service.py   # Structured candidate selection
│   ├── llm/
│   │   ├── prompt_builder.py   # Integration layer prompts
│   │   ├── groq_client.py      # Groq API wrapper
│   │   └── parser.py           # JSON response validation
│   ├── orchestration/
│   │   └── recommender.py      # End-to-end pipeline
│   └── api/                    # FastAPI app (required for the web UI)
│       ├── app.py
│       └── routes.py
├── frontend/                   # React + Vite web application
│   ├── src/
│   │   ├── components/
│   │   ├── lib/api.ts
│   │   └── App.tsx
│   ├── package.json
│   └── vite.config.ts
├── tests/
│   ├── test_filter_service.py
│   ├── test_prompt_builder.py
│   └── test_recommender.py
├── .env.example
├── requirements.txt
└── README.md
```

---

## 9. Configuration

| Variable | Purpose | Example |
|----------|---------|---------|
| `HF_DATASET_NAME` | Hugging Face dataset ID | `ManikaSaini/zomato-restaurant-recommendation` |
| `GROQ_API_KEY` | Groq API key | *(secret — from [Groq Console](https://console.groq.com/keys))* |
| `GROQ_MODEL` | Groq model ID | `llama-3.3-70b-versatile` |
| `MAX_CANDIDATES` | Max restaurants sent to Groq | `30` |
| `TOP_K` | Recommendations returned to user | `5` |
| `DATA_CACHE_PATH` | Local processed dataset path | `data/processed/restaurants.parquet` |
| `CORS_ORIGINS` | Allowed browser origins for the React app | `http://localhost:5173` |

---

## 10. Error Handling & Resilience

| Scenario | Handling |
|----------|----------|
| Dataset download fails | Retry with backoff; fall back to local cache if available |
| No restaurants match filters | Relax constraints or return user-facing guidance |
| LLM returns invalid JSON | Retry once; fallback to rule-based ranking by rating |
| LLM recommends unknown ID | Strip invalid entries; log warning |
| Groq API timeout / rate limit | Exponential backoff respecting Groq rate limits; optional degraded mode (rating-only sort) |
| Missing `GROQ_API_KEY` | Fail fast at startup with clear configuration message |

---

## 11. Security & Privacy

- Store `GROQ_API_KEY` in environment variables, never in source control
- Do not log full LLM prompts containing user free-text if deployed publicly
- Validate and sanitize all user inputs before filtering and prompting
- Rate-limit public API endpoints if exposed beyond local demo use
- The Zomato dataset is read-only; no user PII is persisted by default

---

## 12. Non-Functional Requirements

| Requirement | Target |
|-------------|--------|
| **Latency** | < 3 s end-to-end for a single recommendation request (Groq's fast inference; excluding cold dataset load) |
| **Cold start** | First-run dataset download may take longer; mitigated by local cache |
| **Token efficiency** | Cap candidates at 30; send only essential fields to Groq |
| **Testability** | Core filter and prompt logic covered by unit tests with fixture data |
| **Observability** | Structured logs for filter counts, Groq latency, and parse failures |

---

## 13. Deployment Options

| Environment | Approach |
|-------------|----------|
| **Local dev** | FastAPI (`uvicorn` :8000) + Vite (`npm run dev` :5173), `.env` for secrets |
| **Demo / hackathon** | API on Render/Fly; frontend static host (Netlify/Cloudflare Pages) or same origin |
| **Production-style** | Container (Docker) + FastAPI; serve Vite `dist/` or a reverse-proxied SPA |

**Minimal Docker services:**

- `api` — Python FastAPI application
- `web` — built React SPA (or static files served by the API)
- Volume mount for `data/processed/` cache

---

## 14. Testing Strategy

| Layer | Test Focus |
|-------|------------|
| **Ingestion** | Column mapping, rating/cost parsing, budget band assignment |
| **Filtering** | Location/cuisine/rating/budget combinations; empty-result fallback |
| **Prompt builder** | Correct serialization; candidate cap enforced |
| **LLM parser** | Valid/invalid JSON; hallucinated ID rejection |
| **Orchestrator** | End-to-end with mocked Groq client |
| **API** | Request validation, response schema, CORS |
| **Web UI** | Form validation, empty/loading/error/degraded states, responsive layout |

---

## 15. Future Extensions

- **Semantic search** — Embed restaurant descriptions for fuzzy cuisine/vibe matching
- **User history** — Persist past queries and refine recommendations
- **Multi-cuisine support** — Accept a list of cuisines instead of a single value
- **Geospatial filtering** — Filter by neighborhood or coordinates if available in dataset
- **A/B prompt variants** — Compare explanation quality across prompt templates
- **Caching** — Cache LLM responses for identical preference + candidate hashes

---

## 16. Architecture Decision Summary

| Decision | Choice | Rationale |
|----------|--------|-----------|
| LLM provider | **Groq** | Fast inference, free tier for development, OpenAI-compatible chat API |
| Filter before LLM | Yes | Reduces token usage, latency, and hallucination risk |
| Structured JSON LLM output | Yes | Enables reliable parsing and validation (`response_format: json_object`) |
| In-memory store for MVP | Yes | Dataset size is manageable; simplest path to demo |
| React SPA for product UI | Yes | Quality web UX; backend stays a thin HTTP API |
| FastAPI as required contract | Yes | Frontend never imports Python modules |
| Separate orchestration module | Yes | Keeps UI/API thin; core logic is testable in isolation |

---

## Related Documents

- [`context.md`](./context.md) — Project objectives, workflow, and success criteria
- [`implementation-plan.md`](./implementation-plan.md) — Phase 1 backend and Phase 2 web UI
- [`problemStatement.txt`](./problemStatement.txt) — Original problem statement
