# Infrastructure

Same shape as MyReps: Google Cloud project **`local-digest-518000`** ("local-digest"), region
`us-east1`, two Cloud Run services built by Cloud Build from this repo, Cloud SQL Postgres, secrets
in Secret Manager, tracing in the Langfuse project "local-digest".

> Status: config is in the repo (`*/Dockerfile`, `*/cloudbuild.yaml`). Nothing has been
> provisioned in GCP yet. The steps below are the one-time setup.

## Services
| Service | Source | Notes |
|---|---|---|
| `local-digest-backend` | `backend/Dockerfile` (uv, Python 3.14) | Runs `alembic upgrade head` then uvicorn on :8080. Needs a long request timeout (cron runs inside the request). |
| `local-digest-frontend` | `frontend/Dockerfile` (Vite build → nginx) | Build arg `VITE_GOOGLE_PLACES_API_KEY`. Runtime env `API_UPSTREAM` = the backend's Cloud Run URL; nginx proxies `/api/` there. |

## One-time setup
```bash
gcloud config set project local-digest-518000
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com \
  sqladmin.googleapis.com secretmanager.googleapis.com cloudscheduler.googleapis.com

# Artifact Registry (same repo name Cloud Run source deploys use)
gcloud artifacts repositories create cloud-run-source-deploy --repository-format=docker --location=us-east1

# Cloud SQL (smallest tier; same as MyReps)
gcloud sql instances create local-digest-small --database-version=POSTGRES_17 \
  --tier=db-f1-micro --region=us-east1 --edition=enterprise
gcloud sql databases create local_digest --instance=local-digest-small
gcloud sql users set-password postgres --instance=local-digest-small --password=<DB_PASSWORD>

# Secrets
for s in ANTHROPIC_API_KEY LANGFUSE_PUBLIC_KEY LANGFUSE_SECRET_KEY RESEND_API_KEY \
         SESSION_SECRET CRON_SECRET DB_PASSWORD; do
  gcloud secrets create $s --replication-policy=automatic
  # then: printf '%s' '<value>' | gcloud secrets versions add $s --data-file=-
done
```

Then create the two Cloud Run services (first deploy from the console or `gcloud run deploy`), and
a Cloud Build trigger per service pointing at `backend/cloudbuild.yaml` /
`frontend/cloudbuild.yaml` with an included-files filter on that folder.

### Backend env (Cloud Run)
Secrets → env: `ANTHROPIC_API_KEY`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`,
`RESEND_API_KEY`, `SESSION_SECRET`, `CRON_SECRET`, `DB_PASSWORD`.

Plain env: `ENVIRONMENT=prod`, `DB_SOCKET_PATH=/cloudsql/local-digest-518000:us-east1:local-digest-small`,
`DB_NAME=local_digest`, `LANGFUSE_BASE_URL`, `APP_URL` (the public site URL, i.e. the frontend's), `EMAIL_FROM`.
Add the Cloud SQL connection to the service. Request timeout: 3600s.

The browser only ever talks to the frontend service: its nginx proxies `/api/` to the backend, so
the site is one origin (no CORS, first-party session cookie) and works on plain `*.run.app` URLs.
Unlike MyReps, no `api.` subdomain is needed.

### Weekly sends (Cloud Scheduler)
Daily; the endpoint picks users whose `send_weekday` is today:
```bash
gcloud scheduler jobs create http local-digest-weekly --location=us-east1 \
  --schedule="0 11 * * *" --time-zone=UTC --attempt-deadline=30m \
  --uri="https://<backend Cloud Run URL>/internal/cron/weekly" --http-method=POST \
  --headers="X-Cron-Secret=<CRON_SECRET>"
```

### Email
[Resend](https://resend.com): verify the sending domain, put the key in `RESEND_API_KEY`, set
`EMAIL_FROM`. Without a key (dev), emails are written to `backend/.outbox/`.
