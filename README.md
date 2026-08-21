# AI-Powered Restaurant Recommendation System

Zomato-inspired restaurant recommendations using structured filtering over the [Zomato Hugging Face dataset](https://huggingface.co/datasets/ManikaSaini/zomato-restaurant-recommendation) and ranking with [Groq](https://groq.com/).

## Prerequisites

- Python 3.11 or newer
- A [Groq API key](https://console.groq.com/keys)

## Setup

1. Clone or open this repository and create a virtual environment:

   **Windows (PowerShell):**

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

   **macOS / Linux:**

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

2. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

3. Configure environment variables:

   ```bash
   copy .env.example .env
   ```

   On macOS/Linux use `cp .env.example .env`.

4. Edit `.env` and set `GROQ_API_KEY` to your key from the [Groq Console](https://console.groq.com/keys).

5. Verify configuration loads:

   ```bash
   python -c "from src.config import settings; print(settings.groq_model, settings.max_candidates)"
   ```

   If `GROQ_API_KEY` is missing or empty, you should see a clear validation error pointing to the Groq Console.

## Project layout

```text
docs/           Project context, architecture, implementation plan
src/            Backend: ingestion, filtering, Groq, orchestration, FastAPI
src/api/        REST API (`uvicorn src.api.app:app`)
frontend/       Table & Taste web app (Vite + React)
tests/          Pytest suite and fixtures
data/processed/ Cached normalized dataset
stitch_frontend_folder/  Stitch design reference
```

## Documentation

- [`docs/context.md`](docs/context.md) — objectives and workflow
- [`docs/architecture.md`](docs/architecture.md) — system design
- [`docs/implementation-plan.md`](docs/implementation-plan.md) — Phase 1 backend and Phase 2 web UI
- [`docs/edge-case.md`](docs/edge-case.md) — corner scenarios and expected behavior

## Development status

| Phase | Status |
|-------|--------|
| 1.0 — Project setup | Complete |
| 1.1 — Data ingestion | Complete |
| 1.2 — Filtering | Complete |
| 1.3 — Groq integration | Complete |
| 1.4 — Orchestration + CLI | Complete |
| 1.5 — REST API | Complete |
| 1.6 — Backend tests | Complete (automated; live Groq QA optional) |
| 2 — Web frontend | Complete |

## Ingest the dataset

```bash
python -m src.ingestion.loader
# Force re-download:
python -m src.ingestion.loader --refresh
```

Processed data is written to `data/processed/restaurants.parquet`.

```bash
python -c "from src.store.restaurant_store import RestaurantStore; s=RestaurantStore(); print(len(s.get_all()), s.get_locations()[:5])"
```

## Run the API

Ingest the dataset first, then:

```bash
uvicorn src.api.app:app --reload --port 8000
```

Or: `python -m src.api`

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Store loaded and service status |
| GET | `/locations` | Distinct locations |
| GET | `/cuisines` | Distinct cuisines |
| POST | `/recommendations` | Rank restaurants for user preferences |
| GET | `/docs` | Interactive OpenAPI (frontend contract) |

```bash
curl http://localhost:8000/health
curl http://localhost:8000/locations

curl -X POST http://localhost:8000/recommendations \
  -H "Content-Type: application/json" \
  -d "{\"location\":\"Bangalore\",\"budget\":\"medium\",\"cuisine\":\"Italian\",\"min_rating\":4.0}"
```

CORS is enabled for `http://localhost:5173` by default (`CORS_ORIGINS` in `.env`).

## Run the web app

Requires Node.js 20+ and a running API.

```bash
# Terminal 1 — backend
uvicorn src.api.app:app --reload --port 8000

# Terminal 2 — frontend
cd frontend
copy .env.example .env
npm install
npm run dev
```

Open `http://localhost:5173`. The UI is **Table & Taste**, matching the Stitch design (warm paper, terracotta, Playfair Display + Source Sans 3).

If `npm` is not on your PATH, install [Node.js LTS](https://nodejs.org/) first.

## Run the CLI

```bash
python -m src.main recommend --location Bangalore --budget medium --cuisine Italian --min-rating 4.0
```

## Run tests

```bash
pytest tests/ -v
```

## Deploy (Railway + Vercel)

Production layout: FastAPI on Railway, React SPA on Vercel. Config checked into the repo:

| File | Purpose |
|------|---------|
| `Procfile` / `railway.toml` / `nixpacks.toml` | Railway start command, health check, Python-only build |
| `frontend/vercel.json` | Vercel Node.js build (`framework: null`) + SPA rewrites |
| `.python-version` | Python 3.11 |

Set secrets in the dashboards (not in git):

- Railway: `GROQ_API_KEY`, `CORS_ORIGINS=https://your-app.vercel.app,https://*.vercel.app`
- Vercel: `VITE_API_BASE_URL=https://your-api.up.railway.app`

Full steps: [`docs/deployment-plan.md`](docs/deployment-plan.md).
