# Deployment Plan: Railway (Backend) + Vercel (Frontend)

This document describes how to deploy the restaurant recommendation stack:

| Layer | Platform | Runtime |
|-------|----------|---------|
| Backend API | [Railway](https://railway.app) | FastAPI + Uvicorn (`src.api.app:app`) |
| Frontend | [Vercel](https://vercel.com) | Node.js build → Vite + React SPA (`frontend/`) |

Local development stays unchanged (`localhost:8000` + `localhost:5173`). Production uses two public URLs that talk to each other over HTTPS.

---

## 1. Target Architecture

```
┌──────────────────────────────┐
│  Vercel                      │
│  Static SPA (Table & Taste)  │
│  https://<app>.vercel.app    │
└──────────────┬───────────────┘
               │ HTTPS + CORS
               │ VITE_API_BASE_URL
               ▼
┌──────────────────────────────┐         ┌─────────────────┐
│  Railway                     │         │  Groq API       │
│  FastAPI / Uvicorn           │────────▶│  ranking + text │
│  https://<api>.up.railway.app│         └─────────────────┘
└──────────────┬───────────────┘
               │ first boot / miss
               ▼
┌──────────────────────────────┐
│  Hugging Face dataset        │
│  → Parquet cache on disk     │
└──────────────────────────────┘
```

### Production data flow

1. Browser loads the Vercel SPA.
2. UI calls Railway for `/health`, `/locations`, `/cuisines`, `/recommendations`.
3. Railway filters the cached restaurant catalog, then ranks with Groq.
4. JSON results render as recommendation cards in the browser.

---

## 2. Prerequisites

- GitHub repo connected (this project): [Restaurant-Recommendation-Model-](https://github.com/Kbkahub/Restaurant-Recommendation-Model-)
- [Railway](https://railway.app) account (GitHub login)
- [Vercel](https://vercel.com) account (GitHub login)
- [Groq API key](https://console.groq.com/keys)
- Optional: custom domains for API and web app

Do **not** commit `.env` files. Secrets live only in Railway / Vercel dashboards.

---

## 3. Environment Variables

### 3.1 Railway (backend)

| Variable | Required | Example / notes |
|----------|----------|-----------------|
| `GROQ_API_KEY` | Yes | From Groq Console |
| `GROQ_MODEL` | No | `openai/gpt-oss-120b` (default; replaces retired `llama-3.3-70b-versatile`) |
| `HF_DATASET_NAME` | No | `ManikaSaini/zomato-restaurant-recommendation` |
| `MAX_CANDIDATES` | No | `30` |
| `TOP_K` | No | `5` |
| `DATA_CACHE_PATH` | No | `data/processed/restaurants.parquet` |
| `CORS_ORIGINS` | Yes (prod) | Your Vercel origin(s), comma-separated |

Example production CORS value (update after Vercel gives you a URL):

```text
https://table-and-taste.vercel.app,https://table-and-taste-*.vercel.app
```

Notes:

- Railway injects `PORT`. The start command must bind to `$PORT`, not hard-coded `8000`.
- `restaurants.parquet` is gitignored. On first boot, `RestaurantStore` downloads from Hugging Face via `load_or_ingest` and writes the Parquet cache. Expect a longer cold start on the first deploy.
- Prefer a persistent volume on Railway for `data/processed/` so later restarts skip re-download (optional but recommended).

### 3.2 Vercel (frontend)

| Variable | Required | Example / notes |
|----------|----------|-----------------|
| `VITE_API_BASE_URL` | Yes | `https://<your-service>.up.railway.app` (no trailing slash) |

`VITE_*` vars are baked in at **build time**. After changing them, trigger a Vercel redeploy.

---

## 4. Deploy Backend on Railway

### 4.1 Create the service

1. Open Railway → **New Project** → **Deploy from GitHub**.
2. Select `Kbkahub/Restaurant-Recommendation-Model-`.
3. Set the service root to the **repository root** (Python backend lives at `/`, not `frontend/`).

### 4.2 Build & start

Railway (Nixpacks) should detect Python from `requirements.txt`. Override the start command if needed:

```bash
uvicorn src.api.app:app --host 0.0.0.0 --port $PORT
```

Recommended Railway settings:

| Setting | Value |
|---------|--------|
| Start command | `uvicorn src.api.app:app --host 0.0.0.0 --port $PORT` |
| Health check path | `/health` (liveness — HTTP 200 even while data is still loading) |
| Restart policy | On failure |

Optional `Procfile` at repo root (if you want it checked into git later):

```text
web: uvicorn src.api.app:app --host 0.0.0.0 --port $PORT
```

### 4.3 Configure secrets

In Railway → Variables, add at least:

```text
GROQ_API_KEY=<your-key>
CORS_ORIGINS=https://localhost-placeholder.vercel.app
```

Use a temporary CORS placeholder until the Vercel URL exists, then update it (section 6).

### 4.4 Public URL

1. Railway → service → **Settings** → **Networking** → **Generate Domain**.
2. Copy the HTTPS URL, e.g. `https://restaurant-api-production.up.railway.app`.
3. Verify:

```bash
curl https://<railway-domain>/health
curl https://<railway-domain>/locations
```

`/health` should report the store loaded. If it fails, check deploy logs for Hugging Face download errors or a missing `GROQ_API_KEY`.

### 4.5 First-boot checklist (backend)

- [ ] Deploy succeeds and service is online
- [ ] Logs show dataset download / Parquet write (first run) or cache load
- [ ] `GET /health` returns healthy / store loaded
- [ ] `GET /locations` and `GET /cuisines` return non-empty lists
- [ ] `POST /recommendations` works with a sample body (same as README)

---

## 5. Deploy Frontend on Vercel

### 5.1 Create the project

1. Open Vercel → **Add New** → **Project**.
2. Import the same GitHub repo.
3. Configure:

| Setting | Value |
|---------|--------|
| Framework Preset | **Other** (Node.js — do not pick Vite/Next) |
| Root Directory | `frontend` |
| Install Command | `npm install` |
| Build Command | `npm run build` |
| Output Directory | `dist` |
| Node.js Version | 20.x (or leave default; `engines.node` requires `>=20`) |

`frontend/vercel.json` sets `"framework": null` so Vercel uses a plain Node.js install/build pipeline and publishes `dist`.

### 5.2 Environment variable

In Vercel → Project → **Settings** → **Environment Variables**:

```text
VITE_API_BASE_URL=https://<railway-domain>
```

Apply to **Production** (and Preview if you want preview deploys to hit the same API).

### 5.3 Deploy

1. Click **Deploy**.
2. Copy the production URL, e.g. `https://table-and-taste.vercel.app`.
3. Open the site and confirm preferences load (locations/cuisines from the API).

### 5.4 First-boot checklist (frontend)

- [ ] Build succeeds (`tsc -b && vite build`)
- [ ] Site loads over HTTPS
- [ ] Location / cuisine dropdowns populate from Railway
- [ ] Submitting preferences returns ranked cards (or a clear empty/error state)
- [ ] Browser Network tab shows calls to the Railway origin (not `localhost:8000`)

---

## 6. Wire CORS (required)

The SPA origin must be allowed by FastAPI.

1. After Vercel deploy, copy the exact production origin (scheme + host, no path).
2. On Railway, set:

```text
CORS_ORIGINS=https://<your-app>.vercel.app
```

Include preview URLs if needed (wildcards are supported in code via `CORS_ORIGINS`):

```text
CORS_ORIGINS=https://<your-app>.vercel.app,https://*.vercel.app
```

Wildcard entries (containing `*`) are converted to `allow_origin_regex` in FastAPI. Exact origins stay in `allow_origins`.

3. Redeploy or restart the Railway service so settings reload.
4. Confirm in the browser: no CORS errors in DevTools.

`CORS_ORIGINS` is read by `src.config.Settings` and applied in `src.api.app` via `CORSMiddleware`.

---

## 7. Deployment Order (recommended)

Do this once in this order so URLs exist before cross-configuring:

1. Deploy backend on Railway with `GROQ_API_KEY`.
2. Generate Railway public domain; verify `/health`.
3. Deploy frontend on Vercel with `VITE_API_BASE_URL` = Railway URL.
4. Update Railway `CORS_ORIGINS` to the Vercel origin; restart backend.
5. Smoke-test the full path in the browser.
6. (Optional) Attach custom domains on both platforms and update CORS + `VITE_API_BASE_URL` again.

---

## 8. Smoke Test Script

```bash
# Backend
curl -sS https://<railway-domain>/health
curl -sS https://<railway-domain>/locations | head

curl -sS -X POST https://<railway-domain>/recommendations \
  -H "Content-Type: application/json" \
  -d "{\"location\":\"Bangalore\",\"budget\":\"medium\",\"cuisine\":\"Italian\",\"min_rating\":4.0}"

# Frontend (manual)
# Open https://<vercel-domain>
# Choose location + cuisine → Get recommendations → confirm cards + explanations
```

---

## 9. Operational Notes

### Cold starts & dataset

- First Railway boot may take minutes while Hugging Face data downloads.
- Without a volume, ephemeral disks lose the Parquet cache on some redeploys → re-ingest.
- Mitigation: Railway volume mounted at `data/processed`, or bake a prebuilt Parquet into the image (larger image; only if you accept shipping the dataset).

### Groq limits

- Production traffic shares your Groq quota.
- On rate limits / failures, the UI should show API error banners (existing frontend handling).
- Consider a smaller/faster model for cost (`GROQ_MODEL`) if needed.

### Security

- Never expose `GROQ_API_KEY` to Vercel or the browser.
- Keep CORS locked to known Vercel origins (avoid `*`).
- Prefer HTTPS-only URLs in both `VITE_API_BASE_URL` and `CORS_ORIGINS`.

### Rollbacks

- Railway: redeploy a previous deployment from the dashboard.
- Vercel: promote a prior deployment or revert the Git commit and redeploy.

---

## 10. Optional Hardening (follow-ups)

These are not required for the first public MVP, but useful next:

| Item | Why |
|------|-----|
| ~~`railway.toml` or `Procfile` in repo~~ | Done — see repo root |
| ~~`frontend/vercel.json`~~ | Done — Node.js (`framework: null`) + SPA rewrites |
| Railway volume for `data/processed` | Faster restarts, less HF dependency |
| Custom domains | Stable URLs for CORS and marketing |
| Vercel preview → Railway staging | Safer PR testing |
| Structured logging / uptime checks | Catch `/health` failures early |
| Rate limiting on `/recommendations` | Protect Groq spend |

---

## 11. Definition of Done (production)

Deployment is complete when:

1. Railway serves `/health`, `/locations`, `/cuisines`, `/recommendations` over HTTPS
2. Vercel serves the Table & Taste SPA over HTTPS
3. `VITE_API_BASE_URL` points at Railway
4. `CORS_ORIGINS` includes the Vercel origin
5. End-to-end: pick preferences in the UI → receive grounded, explained recommendations
6. Secrets remain only in platform env vars (not in git)

---

## Related Documents

- [`context.md`](./context.md) — Product goals and workflow
- [`architecture.md`](./architecture.md) — System design
- [`implementation-plan.md`](./implementation-plan.md) — Build phases
- [`edge-case.md`](./edge-case.md) — Empty results, API failures, CORS issues
- [`../README.md`](../README.md) — Local setup and API examples
