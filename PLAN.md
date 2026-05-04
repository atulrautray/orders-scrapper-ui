# GCP Deployment Plan

## Overview

Deploy three projects as a unified GCP setup:

- **orders-scrapper-ui** — FastAPI subscription management service (publicly accessible, always-on)
- **meity-scrapper** — Scrapes MEITY orders, emails subscribers on new entries
- **cci-scrapper** — Monitors CCI antitrust orders, emails subscribers on changes

---

## Architecture

```
┌─────────────────────────────────────────────────────┐
│                      GCP Project                    │
│                                                     │
│  Cloud Run (always-on)         Cloud SQL (Postgres) │
│  orders-scrapper-ui  ──────────────────────────────►│
│                                        ▲            │
│                               direct DB access      │
│  Cloud Run Jobs                        │            │
│  ┌─────────────────┐  ┌──────────────────┐          │
│  │ meity-scrapper  │  │  cci-scrapper    │          │
│  └─────────────────┘  └──────────────────┘          │
│         ▲                      ▲                    │
│  Cloud Scheduler         Cloud Scheduler            │
│  (daily cron)            (daily cron)               │
│                                                     │
│  Secret Manager: SMTP creds, DB password            │
│  Artifact Registry: Docker images                   │
└─────────────────────────────────────────────────────┘
```

Scrapers connect directly to Cloud SQL to read subscribers and read/write their own
state. No GCS needed — scraper state is stored as rows in a `scraper_state` table.

## GCP Services

| Service | Purpose |
|---|---|
| Cloud Run | Hosts orders-scrapper-ui (min 1 instance, public HTTPS) |
| Cloud SQL (PostgreSQL) | Subscription storage + scraper state for all three services |
| Cloud Run Jobs | Runs meity-scrapper and cci-scrapper to completion |
| Cloud Scheduler | Triggers scraper jobs on cron (e.g. daily at 9 AM) |
| Secret Manager | Stores SMTP credentials and DB password |
| Artifact Registry | Stores Docker images for all three services |
| VPC Connector | Allows Cloud Run and Cloud Run Jobs to reach Cloud SQL privately |

**Estimated cost:** ~$10–15/month (dominated by Cloud SQL `db-f1-micro` at ~$7/month)

---

## Database Schema

All three services share one Cloud SQL database. The `scraper_state` table replaces
the local `seen_entries.json` and `data.json` files.

```sql
-- Existing (unchanged)
CREATE TABLE subscriptions (
    id SERIAL PRIMARY KEY,
    email TEXT NOT NULL,
    source TEXT NOT NULL,  -- 'meity' or 'cci'
    UNIQUE(email, source)
);

-- New: replaces seen_entries.json and data.json
CREATE TABLE scraper_state (
    key TEXT PRIMARY KEY,   -- e.g. 'meity:seen_entries', 'cci:case:1234:2024'
    value TEXT NOT NULL,    -- JSON blob or plain string
    updated_at TIMESTAMPTZ DEFAULT now()
);
```

---

## Required Changes

### 1. orders-scrapper-ui

| Change | Detail |
|---|---|
| Replace SQLite with PostgreSQL | Update DB engine to use `asyncpg` or `psycopg2-binary`; read connection string from `DATABASE_URL` env var |
| Add `scraper_state` table migration | Create table on startup alongside subscriptions |
| Add `DATABASE_URL` env var to `.env.example` | Cloud SQL connection string (postgres://user:pass@host/db) |
| Add `Dockerfile` | Required for Cloud Run deployment |

The subscription table schema stays the same — just moves from SQLite to Cloud SQL PostgreSQL.

### 2. meity-scrapper

| Change | Detail |
|---|---|
| Replace `TO_EMAIL` env var with DB query | `SELECT email FROM subscriptions WHERE source = 'meity'` |
| Replace `seen_entries.json` with DB | Read/write state via `scraper_state` table using key `meity:seen_entries` |
| Add `DATABASE_URL` env var | Same Cloud SQL instance as the UI |
| Add `Dockerfile` | Must include Playwright + Chromium (use `mcr.microsoft.com/playwright/python` base or install via apt) |
| Update `.env.example` | Replace `TO_EMAIL` with `DATABASE_URL` |

### 3. cci-scrapper

| Change | Detail |
|---|---|
| Remove local subscription CLI commands | `subscribe`, `unsubscribe`, `list` no longer needed — subscriptions managed by orders-scrapper-ui |
| Replace local subscription lookup with DB query | `SELECT email FROM subscriptions WHERE source = 'cci'` |
| Replace `data.json` with DB | Read/write per-case state via `scraper_state` using keys like `cci:case:<number>:<year>` |
| Keep only the `check` command | Only command that runs in the Cloud Run Job |
| Add `DATABASE_URL` env var | Same Cloud SQL instance as the UI |
| Add `Dockerfile` | Must include Playwright + Chromium |
| Update `.env.example` | Add `DATABASE_URL` |

---

## Implementation Order

### Step 1 — orders-scrapper-ui: Postgres + scraper_state table ✅

- Swapped SQLite for PostgreSQL (`psycopg2-binary`) in `app/db.py`
- Updated both routers to use `%s` placeholders and cursor-based queries
- Replaced deprecated `@on_event("startup")` with `lifespan` context manager in `app/main.py`
- `scraper_state` table created on startup alongside subscription tables
- Added `DATABASE_URL` to `.env.example`
- Added `Dockerfile` (python:3.11-slim, Poetry, uvicorn on port 8080)
- Both scrapers updated: direct DB access, `scraper_state` for persistence, `psycopg2-binary` added as dependency
- All three `Dockerfile`s build successfully
- Live integration test passed against a local Postgres instance (subscribe, 409 duplicate, unsubscribe, 404 missing; all 3 tables confirmed in DB)

### Step 2 — GCP: Foundation infrastructure ✅

```bash
# Create project, enable APIs
gcloud projects create orders-scrapper --name="Orders Scrapper"
gcloud services enable run.googleapis.com sqladmin.googleapis.com \
  secretmanager.googleapis.com \
  artifactregistry.googleapis.com cloudscheduler.googleapis.com \
  vpcaccess.googleapis.com

# Authenticate Docker for Artifact Registry
gcloud auth configure-docker asia-south1-docker.pkg.dev

# Create Artifact Registry repo
gcloud artifacts repositories create scrapers \
  --repository-format=docker --location=asia-south1

# Create Cloud SQL instance
gcloud sql instances create orders-scrapper-db \
  --database-version=POSTGRES_15 --tier=db-f1-micro \
  --region=asia-south1 --storage-type=SSD --storage-size=10GB

gcloud sql databases create subscriptions --instance=orders-scrapper-db
gcloud sql users create appuser --instance=orders-scrapper-db --password=<pass>

# Store secrets
# DB_URL holds the full connection string (not just the password)
echo -n "<smtp_pass>" | gcloud secrets create SMTP_PASS --data-file=-
echo -n "postgresql://appuser:<pass>@/subscriptions?host=/cloudsql/orders-scrapper:asia-south1:orders-scrapper-db" | \
  gcloud secrets create DB_URL --data-file=-

# Grant default compute SA access to read secrets
gcloud projects add-iam-policy-binding orders-scrapper \
  --member="serviceAccount:342499875919-compute@developer.gserviceaccount.com" \
  --role="roles/secretmanager.secretAccessor"
```

### Step 3 — Deploy orders-scrapper-ui to Cloud Run ✅

```bash
# Build and push image
docker build -t asia-south1-docker.pkg.dev/orders-scrapper/scrapers/ui:latest .
docker push asia-south1-docker.pkg.dev/orders-scrapper/scrapers/ui:latest

# Deploy
# NOTE: DATABASE_URL must use postgresql:// (not postgresql+asyncpg://) — psycopg2 does not
# understand SQLAlchemy driver prefixes. The host= param takes the full connection name
# (project:region:instance), not just the instance name.
gcloud run deploy orders-scrapper-ui \
  --image=asia-south1-docker.pkg.dev/orders-scrapper/scrapers/ui:latest \
  --region=asia-south1 --allow-unauthenticated --min-instances=1 \
  --set-env-vars="DATABASE_URL=postgresql://appuser:<pass>@/subscriptions?host=/cloudsql/orders-scrapper:asia-south1:orders-scrapper-db" \
  --set-cloudsql-instances=orders-scrapper:asia-south1:orders-scrapper-db
```

### Step 4 — meity-scrapper and cci-scrapper: direct DB access ✅

- Replaced `TO_EMAIL` / local subscription storage with direct DB queries
- Replaced `seen_entries.json` / `data.json` with `scraper_state` table reads/writes
- Dockerfiles written for both (meity: python:3.12-slim; cci: mcr.microsoft.com/playwright/python)
- Bug fixed: meity `get_subscribers` was querying wrong table name — corrected to `meity_subscriptions`
- All three images build and import cleanly

### Step 5 — Deploy scrapers as Cloud Run Jobs + Schedulers ⬜

```bash
# Build and push scraper images
docker build -t asia-south1-docker.pkg.dev/orders-scrapper/scrapers/meity:latest ../meity-scrapper
docker push asia-south1-docker.pkg.dev/orders-scrapper/scrapers/meity:latest

docker build -t asia-south1-docker.pkg.dev/orders-scrapper/scrapers/cci:latest ../cci-scrapper
docker push asia-south1-docker.pkg.dev/orders-scrapper/scrapers/cci:latest

# Create Cloud Run Jobs
gcloud run jobs create meity-scrapper \
  --image=asia-south1-docker.pkg.dev/orders-scrapper/scrapers/meity:latest \
  --region=asia-south1 \
  --set-env-vars="SMTP_HOST=smtp.gmail.com,SMTP_PORT=587,SMTP_USER=<email>" \
  --set-secrets="SMTP_PASS=SMTP_PASS:latest,DATABASE_URL=DB_URL:latest" \
  --set-cloudsql-instances=orders-scrapper:asia-south1:orders-scrapper-db

gcloud run jobs create cci-scrapper \
  --image=asia-south1-docker.pkg.dev/orders-scrapper/scrapers/cci:latest \
  --region=asia-south1 \
  --set-env-vars="SMTP_HOST=smtp.gmail.com,SMTP_PORT=587,SMTP_USER=<email>" \
  --set-secrets="SMTP_PASS=SMTP_PASS:latest,DATABASE_URL=DB_URL:latest" \
  --set-cloudsql-instances=orders-scrapper:asia-south1:orders-scrapper-db

# Grant the default compute SA permission to invoke Cloud Run Jobs (run once)
gcloud projects add-iam-policy-binding orders-scrapper \
  --member="serviceAccount:342499875919-compute@developer.gserviceaccount.com" \
  --role="roles/run.invoker"

# Create Cloud Schedulers (every hour)
# SA: default compute service account (same one used by Cloud Run Jobs)
gcloud scheduler jobs create http meity-scrapper-hourly \
  --schedule="0 * * * *" \
  --location=asia-south1 \
  --uri="https://asia-south1-run.googleapis.com/apis/run.googleapis.com/v1/namespaces/orders-scrapper/jobs/meity-scrapper:run" \
  --http-method=POST \
  --oauth-service-account-email=342499875919-compute@developer.gserviceaccount.com

gcloud scheduler jobs create http cci-scrapper-hourly \
  --schedule="0 * * * *" \
  --location=asia-south1 \
  --uri="https://asia-south1-run.googleapis.com/apis/run.googleapis.com/v1/namespaces/orders-scrapper/jobs/cci-scrapper:run" \
  --http-method=POST \
  --oauth-service-account-email=342499875919-compute@developer.gserviceaccount.com
```

---

## Environment Variables Summary

### orders-scrapper-ui

| Var | Source |
|---|---|
| `DATABASE_URL` | Secret Manager |

### meity-scrapper

| Var | Source |
|---|---|
| `DATABASE_URL` | Secret Manager |
| `SMTP_HOST` | Cloud Run env var |
| `SMTP_PORT` | Cloud Run env var |
| `SMTP_USER` | Cloud Run env var |
| `SMTP_PASS` | Secret Manager |

### cci-scrapper

| Var | Source |
|---|---|
| `DATABASE_URL` | Secret Manager |
| `SMTP_HOST` | Cloud Run env var |
| `SMTP_PORT` | Cloud Run env var |
| `SMTP_USER` | Cloud Run env var |
| `SMTP_PASS` | Secret Manager |

---

## Notes

- **Schema coupling:** All three services share the DB schema directly. A table rename or
  restructure requires coordinated updates across all three repos. Acceptable at this scale.
- Cloud Run Jobs are billed only for actual execution time (~seconds/day) — very cheap.
- Cloud Run UI service with `--min-instances=1` avoids cold starts for the subscription API.
- Use `asia-south1` (Mumbai) region for lowest latency given the scrapers target Indian government sites.
- The CCI scraper uses Playwright with a headless browser — set Cloud Run Job memory to 2GB+.
