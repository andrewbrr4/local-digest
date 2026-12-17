# Local Digest

A weekly email about what changed near you (restaurants opening, ordinances passed, trails
reopened), researched fresh each week by Claude with web search and tuned to your interests. A
small web app manages your address and preferences, and previews this week's digest on demand.

- Product spec: [docs/SPEC.md](docs/SPEC.md)
- How it works: [docs/DESIGN.md](docs/DESIGN.md)
- Competitors: [docs/COMPETITORS.md](docs/COMPETITORS.md)
- Deploying: [docs/INFRASTRUCTURE.md](docs/INFRASTRUCTURE.md)

## Stack
- **Backend:** Python 3.14, FastAPI, SQLAlchemy 2 (async) + Alembic, Postgres, managed with `uv`;
  lint/format with `ruff`.
- **LLM:** Anthropic SDK 2.x. Server-side web search + structured outputs, no orchestration
  framework. Research/writing on `claude-opus-5-5`, shortlisting on `claude-haiku-5-5`
  (both configurable).
- **Tracing:** Langfuse v5 (OpenTelemetry). Claude calls are captured automatically.
- **Frontend:** React 19, Vite 8, TypeScript 7, TanStack Router (file-based) + Query, Tailwind 4,
  typed API client generated from FastAPI's OpenAPI (`openapi-fetch`); lint with `oxlint`.
- **Hosting:** Google Cloud Run + Cloud SQL + Secret Manager + Cloud Scheduler (GCP project
  `local-digest-518000`). Email via Resend.

## Run locally
Prereqs: `uv`, Node 20.19+, Docker (Postgres 17 runs in a container on port 5433).

```bash
cp .env.example .env              # fill in ANTHROPIC_API_KEY (and Langfuse keys for tracing)
docker compose up -d db           # Postgres; data persists in the pgdata volume

cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload            # :8000

cd ../frontend
npm install
npm run dev                                     # :5173 (proxies /api to :8000)
```

Open http://localhost:5173, enter any email, and use the "Open sign-in link (dev only)" button.
Emails are written to `backend/.outbox/` unless `RESEND_API_KEY` is set.

## Common tasks
```bash
cd backend && uv run pytest                     # tests
cd backend && uv run ruff check . && uv run ruff format .
cd backend && uv run alembic revision --autogenerate -m "..."   # after changing models.py
cd frontend && npm run gen:api                  # regenerate API types (backend must be running)
cd frontend && npx tsc -b && npx oxlint
```
