# ReelFlow

Open-source automation that **scrapes TikTok profiles, writes titles/descriptions with AI, and publishes the
videos to YouTube, Instagram and Facebook on a schedule**, with a dashboard to run it all.
Bring your own keys: Supabase, Apify, OpenRouter or NVIDIA, and your platform tokens. Nothing is shared.

> **Status: Phase 3 of 4 (dashboard UI).** Database, security, configuration, Docker and CI are done and
> tested (phase 1). The worker pipeline — Apify scraping, AI descriptions, yt-dlp download and
> YouTube/Instagram/Facebook publishing on a schedule — is done and tested (phase 2).
> The dashboard UI — landing, auth, onboarding wizard, overview/queue/profiles/connections/logs —
> is done and tested (phase 3).

| Phase | Scope | State |
|---|---|---|
| 1 | Monorepo, Supabase schema + RLS, queue logic, encryption, config, Docker, CI | **done** |
| 2 | Worker: Apify scraper, AI descriptions, scheduler, YouTube/Instagram/Facebook uploaders | **done** |
| 3 | Dashboard: auth, onboarding wizard, profiles, queue, connections, logs, animated UI | **done** |
| 4 | Hardening: retries, notifications, docs, release | **done** — see [readme-upgrade.md](readme-upgrade.md) |

## Quick start

1. **Create a Supabase project** (cloud, or `supabase start` locally).
2. **Apply the schema.** Paste `supabase/bundle.sql` into the Supabase SQL editor,
   or run the files in `supabase/migrations/` in order.
3. **Configure.**
   ```bash
   cp .env.example .env
   openssl rand -base64 32      # paste into ENCRYPTION_KEY, and back it up
   ```
   Fill `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY` from *Project Settings → API*.
4. **Create the storage bucket** (Supabase → Storage): a **public** bucket named `videos`
   (or set `STORAGE_BUCKET`). Instagram publishing needs it to host the video at a public URL.
5. **Run.**
   ```bash
   docker compose up --build
   ```
   Web: http://localhost:3000 (`/api/health`, `/api/ready`). Worker health: http://127.0.0.1:8080/readyz.

Full configuration reference: [CONFIGURATION.md](CONFIGURATION.md).

Check your setup without Docker:

```bash
cd worker && pip install -e ".[dev]" && python -m reelflow_worker doctor
```

## How the pipeline works (phase 2)

The worker runs three cycles on a loop (enable with `SCHEDULER_ENABLED=true`, or run one pass
manually with `python -m reelflow_worker run-once`):

1. **Scrape** — for every account with an Apify token, each active TikTok profile that is due
   (`user_settings.scrape_interval_hours`) is scraped via the configured Apify actor. New videos
   are enqueued into the queue (dedup + ordering handled by the database functions).
2. **Describe** — queued videos without a description get a title + description from the
   user's chosen AI provider (OpenRouter or NVIDIA), respecting their account theme and
   request-rate setting.
3. **Upload** — when an account's upload window allows (daily cap + minimum gap, in the
   account's timezone), the next queued video is claimed atomically, downloaded with yt-dlp,
   and published to every enabled platform:
   - **YouTube**: OAuth refresh token → resumable upload (Data API v3).
   - **Facebook**: page video upload (Graph API).
   - **Instagram**: Reels publish (Graph API) — the video is first uploaded to the public
     Supabase Storage bucket because Instagram requires a public URL.

Platform connections are stored encrypted in `connections`:

| kind | secret (encrypted JSON) | metadata (plain) |
|---|---|---|
| `youtube` | `refresh_token`, `client_id`, `client_secret` | `channel_title` (optional) |
| `facebook` | `access_token` (page token) | `page_id` |
| `instagram` | `access_token` | `ig_user_id` |
| `tiktok` | `refresh_token`, `client_key`, `client_secret` | `tiktok_username` (optional) |
| `apify` / `openrouter` / `nvidia` / `telegram` | the raw token string | — |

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
