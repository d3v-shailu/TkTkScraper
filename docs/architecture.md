# Architecture and tenancy

## Bounded contexts

- **Agency & access:** agency, users, memberships, client workspaces, roles.
- **Discovery:** source profiles, scrape runs, normalized source videos, deduplication.
- **Content studio:** caption drafts, hashtag sets, approval/rejection history.
- **Publishing:** platform accounts, schedules, jobs, attempts, external post IDs.
- **Operations:** audit events, notifications, provider health, usage metering.

## Tenancy rules

Every customer-owned row carries `agency_id`. Client-owned rows also carry `client_id`. Every API handler must scope lookups by both the authenticated agency and the relevant client. Never trust an agency/client identifier supplied by the browser without checking membership and ownership. Before production, enable PostgreSQL Row Level Security (RLS) as defense in depth and add cross-tenant negative tests.

## Data flow

Discovery adapter -> normalized source record -> deduplication -> AI draft -> human approval -> publishing job -> platform adapter -> per-platform result -> audit event.

PostgreSQL is canonical. Google Sheets is an optional import/export integration, not the transactional database. Redis/Celery handles asynchronous work; jobs must be idempotent and have bounded retries.
