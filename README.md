# TikTokUploader

Agency-first content discovery and social publishing SaaS. This monorepo consolidates the workflows from `GoogleSheetsUpdate` (discovery, metadata enrichment, duplicate detection, spreadsheet ingestion) and `uploadAutomation` (media retrieval, platform publishing, scheduling and notifications).

## Product architecture

- **Web:** Next.js + TypeScript agency dashboard.
- **API:** FastAPI service for tenants, clients, social accounts, content items and publishing jobs.
- **Worker:** Celery worker for asynchronous discovery, media processing and publishing.
- **Data:** PostgreSQL for durable tenant-scoped records; Redis for queues and short-lived coordination.
- **Integrations:** adapter boundaries for Apify, OpenRouter, Google Sheets/Drive, YouTube, Meta (Facebook/Instagram), and Telegram.

> This is a production-oriented application foundation, not a claim that every third-party integration is already authorized or live-tested. Add your own API credentials, complete provider OAuth setup, and run the integration test checklist before production use. Only ingest and republish content you own or are authorized to use.

## Quick start (Docker)

1. Copy `.env.example` to `.env` and set strong secrets.
2. Run `docker compose up --build`.
3. API docs: http://localhost:8000/docs
4. Web dashboard: http://localhost:3000
5. API health: http://localhost:8000/health

The first migration/bootstrap step is intentionally explicit. For local development, run:

```bash
docker compose exec api python -m app.scripts.bootstrap
```

This creates the initial agency and admin account using `BOOTSTRAP_*` values. Change the bootstrap password immediately and disable bootstrap credentials afterward.

## Repository layout

```text
apps/
  web/                 Next.js dashboard
services/
  api/                 FastAPI application and REST API
  worker/              Celery tasks and provider adapters
packages/
  contracts/           Shared API/domain contracts
infra/
  postgres/            Database schema and indexes
  docker/              Container build files
docs/
  architecture.md
  workflows.md
  security.md
  integration-matrix.md
tests/
  api/                  API smoke tests
.env.example
docker-compose.yml
```

## Key workflows

1. Agency admin creates client workspaces and invites team members.
2. A client connects authorized TikTok/source profiles and publishing destinations.
3. Discovery job fetches recent videos through the configured source adapter (Apify adapter is scaffolded).
4. Normalization and idempotency checks create tenant-scoped content records.
5. AI metadata enrichment produces draft captions/hashtags; users review and approve.
6. Approved content is scheduled into a publishing job.
7. Worker obtains the authorized media asset, validates it, and calls the destination adapter.
8. Per-platform result is persisted independently; retries use idempotency keys and bounded backoff.
9. Dashboard displays queue, execution history and audit events.

## Important implementation notes

- No secrets are committed. `.env`, tokens and credential files are excluded by `.gitignore`.
- Tenant ownership is represented explicitly in database records. Every production query must be scoped by tenant and authorized membership.
- The included bootstrap is for local setup only. Before internet exposure, replace the development auth implementation with a reviewed identity provider/OIDC flow, enforce MFA for agency admins, and configure HTTPS.
- Provider adapters contain safe interfaces and clear configuration checks. They do not bypass platform restrictions or scrape private content.
- The legacy repositories' Google Sheets contract can be used as an import/export bridge during migration; PostgreSQL is the canonical SaaS source of truth.

## Development

```bash
cd services/api
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload

cd apps/web
npm install
npm run dev
```

See `docs/` before deploying. Use a managed PostgreSQL/Redis service, object storage for media, a secrets manager, centralized logs, backups, monitoring and a CI pipeline for production.
