# Legacy build (archived)

This directory contains the earlier 8-phase "agency SaaS" build (FastAPI + own JWT auth +
SQLAlchemy/Alembic + Celery + Redis + Next.js landing page). It was produced before the
ReelFlow architecture was chosen.

It is **not part of the active ReelFlow codebase** and is kept only for reference — its
ideas (multi-tenancy model, provider registry, integration checklist) may be revisited in
later phases. It is not built, tested or deployed by the root scripts, CI or
`docker-compose.yml`.

The active project lives at the repository root:

- `supabase/` — schema, queue functions, SQL tests
- `worker/` — Python worker (config, crypto, Supabase REST, repositories, health API)
- `web/` — Next.js foundation (env validation, crypto, health/ready endpoints)
- `scripts/` — bundle-sql, test-db, check-all
