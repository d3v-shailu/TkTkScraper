# ReelFlow — Configuration Guide

Everything you can configure, where it lives, and how to set it up. ReelFlow has three
layers of configuration:

| Layer | Where | Who sets it |
|---|---|---|
| **Environment** (`.env`) | server-side, per deployment | the self-hoster |
| **Supabase project** (schema, storage, auth) | Supabase dashboard | the self-hoster |
| **Per-user settings & connections** | dashboard / `user_settings` + `connections` tables | each user, in the UI |

---

## 1. Environment variables (`.env`)

Copy `.env.example` to `.env` and fill it in. Both `web` and `worker` containers read it
(see `docker-compose.yml`).

### 1.1 Supabase (required)

| Variable | Used by | Description |
|---|---|---|
| `SUPABASE_URL` | worker + web server | Project URL, e.g. `https://abcdxyz.supabase.co`. A trailing `/rest/v1` is stripped automatically. |
| `SUPABASE_SERVICE_ROLE_KEY` | worker + web server | **Server-side only.** Bypasses RLS. Never expose it to the browser or logs (it is auto-redacted). |
| `SUPABASE_ANON_KEY` | web server | Public key used server-side to forward the user's JWT. |
| `NEXT_PUBLIC_SUPABASE_URL` | browser | Same URL as above; safe to expose. |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | browser | Same anon key; safe to expose (designed to be public). |

Get all four from **Supabase → Project Settings → API**.

### 1.2 Encryption (required)

| Variable | Description |
|---|---|
| `ENCRYPTION_KEY` | 32-byte key, base64. Every platform/AI token in the `connections` table is encrypted with it (AES-256-GCM, the connection row id is bound in as AAD). Generate with `openssl rand -base64 32` or `python -m reelflow_worker gen-key`. **Back it up** — losing it means every saved credential must be re-entered. |
| `ENCRYPTION_KEY_PREVIOUS` | Optional, comma-separated old keys. After rotating `ENCRYPTION_KEY`, old ciphertexts stay readable until each connection is re-saved. Never remove an old key from here while rows still use it. |

The web app and worker must share the same key(s) — they are tested against shared
vectors in `test-vectors/crypto-v1.json`.

### 1.3 Worker

| Variable | Default | Description |
|---|---|---|
| `SCHEDULER_ENABLED` | `false` | `true` runs the scrape/describe/upload cycles inside the worker process. Leave `false` if you prefer cron + `run-once`. |
| `WORKER_ID` | hostname | Stable name used in logs and as upload-claim owner. Set it if the hostname changes (e.g. container restarts) so stale claims can be recovered. |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`. |
| `HEALTH_HOST` / `HEALTH_PORT` | `0.0.0.0` / `8080` | Health endpoint: `/healthz`, `/readyz`. |

**Tuning knobs (all optional, validated ranges in parentheses):**

| Variable | Default | Description |
|---|---|---|
| `REQUEST_TIMEOUT_SECONDS` | 30 (1–300) | Timeout for Supabase REST calls. |
| `SCRAPE_POLL_SECONDS` | 300 (5–86400) | How often the scrape cycle runs. |
| `DESCRIBE_POLL_SECONDS` | 120 (5–86400) | How often the describe cycle runs. |
| `UPLOAD_POLL_SECONDS` | 60 (5–86400) | How often the upload cycle runs. |
| `APIFY_POLL_SECONDS` | 5 (1–60) | Poll interval while waiting for an Apify actor run. |
| `APIFY_MAX_WAIT_SECONDS` | 300 (10–3600) | Give up waiting for an Apify run after this. |
| `IG_POLL_SECONDS` | 10 (1–60) | Poll interval while Instagram processes a reel. |
| `IG_MAX_WAIT_SECONDS` | 600 (10–3600) | Give up waiting for Instagram after this. |
| `DOWNLOAD_DIR` | `downloads` | Where yt-dlp saves videos (deleted after all uploads). |
| `STORAGE_BUCKET` | `videos` | Public Storage bucket used to host videos for Instagram. |
| `OPENROUTER_BASE_URL` | `https://openrouter.ai/api/v1` | Override for testing/proxying. |
| `NVIDIA_BASE_URL` | `https://integrate.api.nvidia.com/v1` | Override for testing/proxying. |
| `DEFAULT_OPENROUTER_MODEL` | `openai/gpt-4o-mini` | Used when a user has not picked a model. |
| `DEFAULT_NVIDIA_MODEL` | `meta/llama-3.1-70b-instruct` | Used when a user has not picked a model. |

### 1.4 Web

| Variable | Default | Description |
|---|---|---|
| `NEXT_PUBLIC_APP_URL` | `http://localhost:3000` | Canonical URL, used in links/redirects. |

Invalid values fail fast at startup with a plain-language list of every problem
(see `worker/reelflow_worker/config.py` and `web/src/lib/env.ts`).

---

## 2. Supabase project setup (one-time)

1. **Create the project** (cloud, or `supabase start` locally).
2. **Apply the schema**: paste `supabase/bundle.sql` into the SQL editor, or run
   `supabase/migrations/0001_schema.sql` then `0002_queue_functions.sql` in order.
   This creates the tables, RLS policies, and the queue/scheduling SQL functions.
3. **Create the Storage bucket**: a **public** bucket named `videos` (or set
   `STORAGE_BUCKET`). Instagram publishing needs it to host the video at a public URL.
4. **Auth**: enable the providers you want in Supabase → Authentication. Every new user
   automatically gets a `user_settings` row (trigger `on_auth_user_created`).
5. **Verify**: `cd worker && python -m reelflow_worker doctor` with real env values.

---

## 3. Per-user settings (`user_settings`, edited on the dashboard Settings page)

| Setting | Default | Description |
|---|---|---|
| `ai_provider` | `openrouter` | `openrouter` or `nvidia`. |
| `ai_primary_model` | *(worker default)* | Model id sent to the provider, e.g. `openai/gpt-4o-mini`. |
| `ai_fallback_model` | — | Used if the primary model errors. |
| `ai_requests_per_minute` | 20 (1–600) | Rate limit for description requests. |
| `apify_actor_id` | `clockworks~tiktok-scraper` | Which Apify actor scrapes the profiles (1–120 chars). |
| `scrape_interval_hours` | 24 (1–168) | A profile is scraped again after this many hours. |
| `timezone` | `UTC` | IANA name (validated); used for scheduling windows. |
| `notify_on_success` / `notify_on_failure` / `notify_summary` | `true` | Notification preferences (consumed in phase 4). |

---

## 4. Accounts (publishing destinations)

Each account is one brand/destination with its own schedule:

| Field | Default | Description |
|---|---|---|
| `name`, `slug` | — | Display name and URL-safe slug (unique per user). |
| `timezone` | `UTC` | Upload windows are computed in this timezone. |
| `region` | `india` | `india` or `usa`. |
| `videos_per_day` | 1 (1–6) | Daily upload cap. Also drives the minimum gap: 24h ÷ cap. |
| `posting_times` | `{}` | Optional explicit posting times (`HH:MM` array); when set they take precedence over the even-spread gap. |
| `enabled_platforms` | all three | Any non-empty subset of `youtube`, `instagram`, `facebook`. |
| `queue_mode` | `newest_first` | `newest_first` or `oldest_first` queue ordering. |
| `max_attempts` | 5 (1–20) | Retries before a video's platform upload is marked `failed`. |
| `paused` | `false` | Paused accounts are skipped by the upload cycle. |

Queue insertion order ("right after the last fully-uploaded row"), dedup, claiming and
the daily-cap + minimum-gap gate all live in SQL functions (`0002_queue_functions.sql`),
not in the worker.

---

## 5. Connections (credentials)

Stored **encrypted** in `connections` (`secret_ciphertext` = `v1.…`, AES-256-GCM).
Non-secret details go in plain `metadata`. Add them on the dashboard Connections page
(the web API encrypts with the connection id bound in before inserting).

| kind | secret (encrypted) | metadata (plain) | Where to get it |
|---|---|---|---|
| `youtube` | `{"refresh_token", "client_id", "client_secret"}` | `channel_title` (optional) | Google Cloud project with YouTube Data API v3 enabled; OAuth consent screen; an OAuth client; exchange the auth code for a refresh token offline. Note: uploads from **unaudited** projects may be forced private — plan for Google's API audit or test privately. |
| `facebook` | `{"access_token"}` (page token) | `page_id` | Meta app → get a user token with `pages_manage_posts`, exchange for a long-lived token, then a page token for the target page. |
| `instagram` | `{"access_token"}` | `ig_user_id` | Requires an IG **Business/Creator** account linked to a Facebook page; token from the same Meta app with `instagram_content_publish`. |
| `apify` | raw token string | — | Apify → Settings → API & Integrations → API token. |
| `openrouter` | raw token string | — | OpenRouter → Keys. |
| `nvidia` | raw token string | — | NVIDIA build.nvidia.com → API key. |
| `telegram` | raw bot token | e.g. `chat_id` | BotFather bot token. (Notifications are a phase-4 feature; the connection kind already exists.) |

Platform connections (`youtube`/`facebook`/`instagram`) belong to an **account**;
`apify`/`openrouter`/`nvidia`/`telegram` are account-wide (per user). A connection whose
ciphertext cannot be decrypted is marked `error` and skipped, so one bad row never stops
the account.

---

## 6. TikTok profiles

Added per account on the dashboard Profiles page:

| Field | Default | Description |
|---|---|---|
| `username` | — | Lowercase, no leading `@` (`^[a-z0-9._]{1,64}$`). |
| `theme` | — | Optional ≤60-char hint passed to the AI when writing descriptions. |
| `video_limit` | 500 (1–5000) | Max videos kept per profile. |
| `active` | `true` | Inactive profiles are not scraped. |
| `initial_scraped` | `false` | Set by the worker after the first (backfill) scrape. |

---

## 7. Running it

```bash
docker compose up --build          # web on :3000, worker health on :8080
```

Without Docker:

```bash
cd worker && pip install -e ".[dev]"
python -m reelflow_worker doctor    # verify config, key, database
python -m reelflow_worker serve     # health endpoints + scheduler (if enabled)
python -m reelflow_worker run-once  # one scrape/describe/upload pass; cron-friendly
python -m reelflow_worker gen-key   # print a new ENCRYPTION_KEY
```

**First real run:** start with one account, one profile, and `run-once` — the external
APIs (Apify, OpenRouter/NVIDIA, YouTube/Meta) are only tested against mocks so far.

Check everything in CI style: `bash scripts/check-all.sh` (DB tests need a local
Postgres 15+).

---

## 8. Key rotation & troubleshooting

**Rotate `ENCRYPTION_KEY`:**
1. `python -m reelflow_worker gen-key` → new key.
2. Move the old key into `ENCRYPTION_KEY_PREVIOUS` (comma-separated if several).
3. Restart; re-save connections in the dashboard; once all are re-saved, drop the old key.

**Common problems:**

| Symptom | Fix |
|---|---|
| Startup fails with `Invalid configuration: …` | Read the listed item; it names the variable and what is wrong. |
| `doctor` fails on the database | Check `SUPABASE_URL`/service key and that the migrations were applied. |
| Uploads never start | Account paused? Outside the daily cap / minimum gap? Platform connection missing or in `error`? Check the dashboard Queue/Logs pages. |
| Instagram upload fails | Bucket `videos` must exist and be **public**; IG account must be Business/Creator linked to a Facebook page. |
| YouTube video is private | Expected for unaudited Google projects — request the API audit or keep test uploads private. |
| `failed to decrypt` in logs | The `ENCRYPTION_KEY` changed without `ENCRYPTION_KEY_PREVIOUS`; re-save the affected connection. |
