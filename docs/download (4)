# ReelFlow

Open-source automation that **scrapes TikTok profiles, writes titles/descriptions with AI, and publishes the
videos to YouTube, Instagram and Facebook on a schedule**, with a dashboard to run it all.
Bring your own keys: Supabase, Apify, OpenRouter or NVIDIA, and your platform tokens. Nothing is shared.

> **Status: Phase 1 of 4 (foundation).** Database, security, configuration, Docker and CI are done and
> tested. The scraper/uploader pipeline (phase 2) and the dashboard UI (phase 3) are next.

| Phase | Scope | State |
|---|---|---|
| 1 | Monorepo, Supabase schema + RLS, queue logic, encryption, config, Docker, CI | **done** |
| 2 | Worker: Apify scraper, AI descriptions, scheduler, YouTube/Instagram/Facebook uploaders | next |
| 3 | Dashboard: auth, onboarding wizard, profiles, queue, connections, logs, animated UI | planned |
| 4 | Hardening: retries, notifications, docs, release | planned |

## Quick start

1. **Create a Supabase project** (cloud, or `supabase start` locally).
2. **Apply the schema.** Paste `supabase/setup.sql` into the Supabase SQL editor,
   or run the files in `supabase/migrations/` in order.
3. **Configure.**
   ```bash
   cp .env.example .env
   openssl rand -base64 32      # paste into ENCRYPTION_KEY, and back it up
   ```
   Fill `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY` from *Project Settings → API*.
4. **Run.**
   ```bash
   docker compose up --build
   ```
   Web: http://localhost:3000 (`/api/health`, `/api/ready`). Worker health: http://127.0.0.1:8080/readyz.

Check your setup without Docker:

```bash
cd worker && pip install -e ".[dev]" && python -m reelflow_worker doctor
```

## Development

```bash
bash scripts/check-all.sh      # DB tests + worker lint/types/tests + web types/tests/build
```

`scripts/test-db.sh` needs a reachable Postgres 15+ (it creates and drops a throwaway database).

## What the tests cover

* **Database (real Postgres):** queue ordering incl. rank exhaustion, idempotent enqueue, multi-worker
  claiming, retry/stale recovery, scheduling window across time zones, RLS isolation between users,
  column-level protection of encrypted secrets, cross-tenant foreign keys, cascades.
* **Worker:** encryption (incl. shared test vectors with the web app), config validation, REST client retry
  rules, repositories, log redaction, health endpoints. Strict `mypy` and `ruff` pass.
* **Web:** encryption compatibility with Python, env validation, production build, health endpoints.

Docker images are written but were not built in the environment this phase was developed in:
run `docker compose build` once and report any problem.

## Things to know before you rely on it

* **Platform credentials are yours to create.** Each self-hoster needs their own Google Cloud project
  (YouTube Data API) and Meta app (Instagram/Facebook). As far as we know, YouTube restricts videos uploaded
  by *unaudited* API projects to private visibility, so plan for Google's API audit or test with private videos.
* **Respect content rights and platform policy.** Re-publishing other creators' videos can violate copyright
  and YouTube/Meta "reused/unoriginal content" rules. Only automate content you own or are licensed to post.
* **Back up `ENCRYPTION_KEY`.** Without it stored tokens cannot be decrypted.

See [docs/architecture.md](docs/architecture.md) and [docs/security.md](docs/security.md). MIT licensed.
