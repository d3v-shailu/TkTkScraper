# Repository audit (2026-11-21)

## Scope and source repositories

This audit covers the supplied workspace. The two requested source repositories are [GoogleSheetsUpdate](https://github.com/d3v-shailu/GoogleSheetsUpdate) and [uploadAutomation](https://github.com/d3v-shailu/uploadAutomation). This workspace has no `.git` directory or configured remotes, and the GitHub pages were not retrievable in the current environment. Their source trees and histories therefore could not be compared. The README describes this checkout as a consolidation of both workflows; that claim still needs verification against the linked repositories before migration parity can be asserted.

## Architecture

- `apps/web`: Next.js 15 / React 19 TypeScript app. Currently one client-rendered dashboard page and a small global stylesheet.
- `services/api`: FastAPI app with SQLAlchemy async models, bearer JWT dependency, route modules, Celery setup, provider registry and a bootstrap script.
- `infra/postgres`: RLS policy sketch only.
- `packages/contracts`: one content JSON schema.
- `tests/api`: one health endpoint smoke test.
- PostgreSQL, Redis, API, worker and web services are described in `docker-compose.yml`. Native local API/web startup instructions exist in `README.md`; PostgreSQL and Redis still need to be started separately.

## Existing functional behavior

- Health endpoint.
- Local bootstrap can create an agency, owner user, and membership; password hashing is used.
- Login checks password and active status and returns a short-lived JWT.
- Client creation/listing, social-account placeholder records, and content creation/listing use database operations and agency filters.
- Content-source deduplication is constrained per agency.
- Publishing requests create idempotency-keyed queue rows; immediate publishing is enqueued to Celery.
- CORS is limited to the configured web origin.

These are foundation-level functions. Provider calls, OAuth, real dashboard statistics, content workflow transitions, invitations, email flows, and most requested SaaS behaviors are not implemented.

## Non-functional or misleadingly presented behavior

- The dashboard uses hardcoded clients, metrics, activity and publication rows. Navigation and most controls only change local state; account linking only displays an alert. The screen explicitly identifies demo data and pending API integration.
- Creating a social account creates a `pending_oauth` database record; it does not connect an account.
- Provider adapters always raise a not-configured error. Discovery has no API route; AI and Google integrations are not wired.
- The publish worker calls a placeholder provider and does not update job state, confirm a platform result, or persist attempts.
- Only client creation/listing and content/account/job listing/creation routes exist. No edits, deletes, approvals, scheduling UI, calendar, analytics or activity endpoints exist.
- Role checks are limited to client creation. Login chooses the first membership without agency selection. Refresh, logout/revocation, registration, invitations, password reset and email verification are absent.
- `init_db()` uses `create_all()` in development. The Alembic directory has no working environment/configuration or revisions, so schema evolution is not established.
- Billing, usage limits, notifications, team assignments, client preferences, media uploads and token encryption are absent.

## Security and data integrity findings

- JWT signing has a built-in development fallback secret. Configuration does not reject weak secrets in non-development environments.
- JWT claims carry agency and role values that are not revalidated against a current membership on each request; membership removal/role changes do not revoke existing tokens.
- Membership roles are free-form strings. Most routes do not have explicit role/permission checks.
- Several records carry agency and client IDs but the original schema only had independent foreign keys. That permitted mismatched tenant/client relationships through direct database writes. Composite tenant-aware constraints have now been added to the ORM models for clients, content, social accounts and publishing jobs; a database migration is still required to apply them to deployed databases.
- RLS is a template and is not enabled. The app does not set a per-transaction tenant context.
- OAuth tokens are not stored, so encryption/token refresh is not implemented. Do not treat pending account rows as connected accounts.
- Upload validation, rate limiting, secure headers, audit-event writes, CSRF design, dependency scans, and production secret validation are absent.
- `docker-compose.yml` contains development database credentials in the compose file. Keep it local-only and move deploy-time credentials to secret configuration.

## Frontend/API integration gaps

There is no API client, auth state, protected route logic, loading/error/empty state integration, or API-backed dashboard data. No frontend form submits to an API. The one dashboard page contradicts the no-fake-data acceptance criterion, although it labels the data as demo data.

## Database gaps

Only agencies, users, memberships, clients, social accounts, content, publishing jobs and audit-event tables exist. There are no migrations, database-enforced role/status values, session/refresh-token records, invites, drafts/revisions, publishing attempts/history, discovery runs/sources, AI generations, notifications, usage/subscriptions, or client-member assignments. Timestamps and indexes are sparse. The model-level tenant relationship constraints added during this audit need an Alembic revision before they protect any existing database.

## Prioritized implementation plan

1. **Phase 1 — audit and architecture:** preserve this report; compare both linked repos and map every legacy Sheets/discovery/upload/notification behavior before moving data or claiming parity.
2. **Phase 2 — database and tenant boundary:** establish Alembic configuration and baseline revisions; migrate composite tenant/client constraints; add tenant isolation negative tests; add RLS only after transaction context propagation is reliable; define state/role constraints and migration policy.
3. **Phase 3 — identity and authorization:** secure configuration, membership-backed authorization, role enum/policy, multi-agency selection, refresh/session revocation, registration and account recovery.
4. **Phase 4 — client and team management:** scoped CRUD, invitations, assignments and audit history.
5. **Phases 5–10 — providers and content lifecycle:** implement official OAuth adapters, discovery ingestion, workflow transitions, AI, idempotent publish attempts, and Google import/export with per-provider credential setup and contract tests.
6. **Phase 11 — billing/usage:** add metering and limits before connecting a payment processor.
7. **Phase 12 — UI and verification:** replace demo records with API-backed pages, explicit empty/error states, then run backend, frontend and integration checks.

## Verification status

This report is based on source inspection only. No test suite was run during the audit. GitHub repository comparison was unavailable. The ORM constraints are not active in an existing database until a migration is created and applied.
