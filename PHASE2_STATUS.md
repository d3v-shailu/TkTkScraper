# Phase 2 — Finalization Report

Date: 2026-11-25. Scope: the worker pipeline (per the plan approved in the Claude chat):
Apify scraper → AI descriptions → queue → YouTube / Instagram / Facebook publishing,
plus the scheduler that ties it together.

## What was built (all in `worker/reelflow_worker/`)

| Module | Purpose |
|---|---|
| `apify.py` | Apify v2 client: start actor run, poll, read dataset; tolerant item mapping (candidate keys per field), URL-less rows dropped instead of crashing the run |
| `ai.py` | `OpenAICompatibleProvider` serving **OpenRouter** and **NVIDIA** (same chat-completions shape, different base URL/model); defensive JSON parsing with plain-text fallback; per-user model + provider from `user_settings` |
| `downloads.py` | yt-dlp subprocess wrapper (mp4, 500 MB cap, injectable runner), best-effort cleanup |
| `storage.py` | Supabase Storage upload + public URL builder (Instagram needs a public video URL) |
| `publishers/` | `youtube.py` (OAuth refresh → resumable upload), `facebook.py` (page video upload), `instagram.py` (REELS: create → poll FINISHED → media_publish), `base.py` (secret JSON parsing), factory `build_publisher` |
| `repositories/profiles.py` | accounts, per-user settings, due profiles (never-scraped ∪ overdue), mark scraped |
| `repositories/runs.py` | scrape/upload run rows for the dashboard history |
| `scheduler.py` | the three cycles (`scrape_cycle`, `describe_cycle`, `upload_cycle`) + `run_all_cycles` |
| `app.py` | APScheduler (background) wired into the FastAPI lifespan; fresh DB client per job run; a crashing cycle logs and never kills the scheduler |
| `cli.py` | new `run-once` command (one full pipeline pass; cron-friendly) |

Design decisions carried over from the phase-1 schema:
- Queue ordering/dedup/attempts stay in the database (`enqueue_video`, `claim_next_upload`,
  `mark_upload_result`, `account_upload_window`) — the worker only orchestrates.
- The old "insert after the last fully-uploaded row" rule and the daily cap + minimum gap
  per timezone are enforced by those SQL functions, not by Python.
- One video download is shared by all its platform uploads; the file is deleted afterwards.
- Instagram is the only platform needing Storage; the upload happens once per video and
  the public URL is bound into the publisher.
- A connection whose ciphertext cannot be decrypted is marked `error` and skipped, so one
  bad row never stops the account.

## Connection secret formats (stored encrypted, AES-256-GCM)

- `youtube`: `{"refresh_token", "client_id", "client_secret"}`
- `facebook`: `{"access_token"}` + metadata `{"page_id"}`
- `instagram`: `{"access_token"}` + metadata `{"ig_user_id"}`
- `apify`, `openrouter`, `nvidia`, `telegram`: the raw token string

## Verification (all run locally)

- **125 worker tests pass** (66 from phase 1 + 59 new), including:
  - Apify run/poll/dataset flows, mapping and failure paths
  - AI JSON parsing, fenced output, fallback, HTTP errors; both providers' request shape
  - yt-dlp command construction, failure, timeout, cleanup
  - Storage upload + public URL; YouTube refresh + resumable init + PUT; Facebook multipart;
    Instagram create → poll → publish; factory validation
  - Full upload cycle: window gating, claim, per-platform results, skip-on-missing-connection,
    download-failure marking, file cleanup, paused accounts
- `ruff check` clean, `mypy --strict` clean.
- Worker Docker image rebuilt with the new dependencies and still builds.

## Not verified / honest limits

- No real Apify/OpenAI/Graph API calls were made — external APIs are tested against mocks.
  First real run should start with one profile and `run-once`.
- Instagram requires an IG **Business/Creator** account linked to a Facebook page, and the
  `videos` Storage bucket must be public; both are setup steps, not code.
- YouTube uploads from unaudited Google projects may be forced private (README caveat).
- The scheduler is a single-process background scheduler; running multiple worker containers
  is safe for uploads (atomic claim) but scrape cycles could overlap — acceptable for now,
  revisit in phase 4 if needed.
