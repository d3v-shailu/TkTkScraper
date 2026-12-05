# Phase 4 upgrade — notifications, connection health, worker leases, OAuth

This document describes the first slice of **phase 4 (hardening)**: the four gaps that
blocked ReelFlow from running as a real product, as identified in the production-readiness
review. Everything here is implemented and tested; see "Verification" at the bottom.

| # | Gap | What was added |
|---|---|---|
| 1 | Notifications were configured in the schema but never implemented | `worker/reelflow_worker/notify.py` — Telegram notifier wired into the pipeline |
| 2 | Tokens were pasted by hand; nothing validated them | `web/src/app/api/oauth/*` + `web/src/lib/oauth.ts` — one-click Google/Meta connect |
| 3 | `expires_at` / `last_checked_at` / `status` were never updated | `worker/reelflow_worker/health.py` — connection health cycle |
| 4 | Two worker containers could scrape the same profile at once | `supabase/migrations/0003_leases.sql` + `worker/reelflow_worker/leases.py` |

## 1. Migrate the database

Existing projects: run `supabase/migrations/0003_leases.sql` in the Supabase SQL editor
(fresh projects: paste the regenerated `supabase/bundle.sql`, or re-run all migrations).
It adds a `worker_leases` table plus `acquire_lease` / `release_lease` functions and
bumps `app_meta.schema_version` to **3** — the worker now refuses to start against
schema version 2, so migrate before deploying.

## 2. Telegram notifications

* Create a bot with **@BotFather**, add a `telegram` connection on the dashboard
  (bot token as the secret, your chat id in the metadata `chat_id` field).
* The worker then respects the three flags in user settings (all default on):
  * `notify_on_success` — “✅ 2 video(s) uploaded for *Brand*” after each successful upload run
  * `notify_on_failure` — upload failures, and scrape failures, with the first error
  * `notify_summary` — one end-of-pass digest (`📋 … 2 new video(s), 2 described, 1 uploaded…`),
    sent only when the pass actually did something, so idle polls never spam the chat
* Every send is best effort: a broken bot or a missing chat id is logged
  (source `notifier`) and never breaks the cycle that reported the event.

## 3. Connection health checks

A fourth scheduler cycle runs every `CONNECTIONS_POLL_SECONDS` (default 1 h) and
re-checks every connection whose `last_checked_at` is older than
`CONNECTIONS_CHECK_HOURS` (default 24 h):

| kind | check |
|---|---|
| `youtube` | refresh grant against `oauth2.googleapis.com` (tokens are discarded; publishers mint their own) |
| `facebook` | GET the stored page id on the Graph API |
| `instagram` | GET the stored IG business account id on the Graph API |
| `apify` | `GET /v2/users/me` |
| `openrouter` | `GET /api/v1/key` |
| `nvidia`, `telegram` | no cheap online check; only `last_checked_at` refreshes (telegram is exercised naturally when a notification is sent) |

Outcomes: a **rejected credential** is marked `error` (the upload cycle skips it, and the
dashboard shows the reason + a log line); a **network blip** keeps the connection usable
and only records a warning message — a temporary outage must not pause publishing.

## 4. Scrape lease (multi-worker safety)

`scrape_cycle` now takes the `scrape_cycle` lease for `SCRAPE_LEASE_SECONDS`
(default 900 s) before doing anything and releases it in a `finally` block. A worker
that finds the lease held skips the pass. The lease fails **open** on database errors:
an outage loses mutual exclusion for one pass instead of stopping scraping.

## 5. OAuth connect flows (Google / Meta)

When the environment below is set, the dashboard shows **Connect with Google** /
**Connect with Meta** buttons on the Connections page; otherwise the manual token form
still works exactly as before.

* **Google** (`/api/oauth/google/start?account=<brand id>`): requests the
  `youtube.upload` + `youtube.readonly` scopes with `access_type=offline` and
  `prompt=consent`, exchanges the code, fetches the channel title, and stores the
  `youtube` connection (refresh token + client id/secret) on that brand.
* **Meta** (`/api/oauth/meta/start?account=<brand id>`): requests
  `pages_show_list, pages_read_engagement, pages_manage_posts, instagram_basic,
  instagram_content_publish`, exchanges the code → short-lived → long-lived token
  (~60 days), then stores one `facebook` connection per page (up to 5) and, when the
  page has a linked business account, an `instagram` connection with the same page
  token. Rows are stamped with `expires_at` ≈ 55 days out so the health cycle flags
  them before they die.
* CSRF: the start routes set a signed, HttpOnly state cookie (HMAC-SHA256 keyed with
  `ENCRYPTION_KEY`, 10-minute TTL, provider + user + brand bound in); the callbacks
  verify it against the signed-in user before touching anything. Brand ownership is
  checked with the user-scoped client; secrets are written only via the service role.

Environment variables (see `.env.example`):

```
GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET   # Google Cloud → OAuth client (web)
META_APP_ID / META_APP_SECRET             # Meta app (Facebook Login for Business)
```

Redirect URIs to register: `{APP_URL}/api/oauth/google/callback` and
`{APP_URL}/api/oauth/meta/callback`. For local development `http://localhost:3000/...`
is accepted by both providers (Meta needs it listed in the app settings).

## Configuration reference (new keys)

| key | default | meaning |
|---|---|---|
| `SCRAPE_LEASE_SECONDS` | `900` | how long one worker owns the scrape lease |
| `CONNECTIONS_POLL_SECONDS` | `3600` | cadence of the health-check cycle |
| `CONNECTIONS_CHECK_HOURS` | `24` | re-check a connection after this many hours |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | unset | enables the Google connect button |
| `META_APP_ID` / `META_APP_SECRET` | unset | enables the Meta connect button |

## Verification

* **Worker:** `pytest` — 150 tests pass (18 new: notifier, health cycle, leases),
  `ruff check` clean, `mypy --strict` clean. Existing cycle tests were extended for the
  new lease RPC and the per-account settings read.
* **Web:** `tsc --noEmit` clean, `vitest` 25/25 (new OAuth state round-trip/tamper tests).
* **Not verified live:** real Telegram sends, real Google/Meta OAuth round-trips and the
  production Docker build — external services stay mocked in tests by design. Do a
  first end-to-end pass with one brand and `python -m reelflow_worker run-once`.

---

# Upgrade round 2 — organizations, teams, plans & Stripe billing

The second slice of phase 4 turns ReelFlow from a single-user tool into a real multi-tenant
SaaS: every user gets an organization, teammates can be invited into it, plans cap what an
organization can create, and Stripe subscriptions upgrade it.

## 1. Migrate the database

Run `supabase/migrations/0004_orgs_billing.sql` (or the regenerated `supabase/bundle.sql`
on a fresh project). It:

* adds `organizations` + `memberships` + a seeded `plans` table (free / pro / business);
* replaces the user-scoped RLS policies with org-scoped ones — a member now sees every
  row whose owner shares an organization with them (`can_access_user` / `is_org_member`
  security-definer helpers);
* gives every user a **personal organization** automatically: the signup trigger creates
  one, and a backfill block creates one for each pre-existing user, so no data moves and
  no onboarding changes;
* bumps `app_meta.schema_version` to **4** — the worker refuses older schemas, migrate
  before deploying.

Key design point: domain rows (brands, profiles, videos, connections, logs) keep their
existing `user_id`, which now means *"the org owner this data belongs to"*. The dashboard
resolves the acting user to their org and writes under the owner's id (`resolveActor` in
`web/src/lib/api.ts`), so the worker pipeline is **completely unchanged** while teams get
full shared access through RLS. Roles: `owner` / `admin` / `member` — only owners and
admins manage the team.

## 2. Plans & enforcement

| plan | price | brands | TikTok profiles | videos/day per brand |
|---|---|---|---|---|
| free | $0 | 1 | 2 | 2 |
| pro | $19/mo | 3 | 10 | 6 |
| business | $49/mo | 10 | 40 | 6 |

* New organizations start on **pro with a 30-day trial**; when the trial lapses without an
  active subscription, `effective_plan_for_user` falls back to `free` (limits apply to new
  creations; existing rows are grandfathered).
* Enforced server-side in the API routes via the `plan_limits_for_user` RPC: creating a
  brand or profile beyond the plan returns a clear upgrade message, and `videos_per_day`
  is capped at the plan maximum on create *and* update.
* Usage shown on the Billing page comes from the live `org_usage` view (accounts,
  profiles, uploads this month) — no counters to maintain.

## 3. Team page (`/dashboard/team`)

Invite by email (Supabase `inviteUserByEmail` creates the user and sends the invite),
remove members (owner rows are protected; nobody removes themselves), member list with
role badges. Membership rows store the invited email so the list needs no extra auth
lookups.

## 4. Stripe billing

Environment (all optional — unset keeps the Billing page informational only):

```
STRIPE_SECRET_KEY / STRIPE_WEBHOOK_SECRET
STRIPE_PRICE_PRO / STRIPE_PRICE_BUSINESS   # price ids created in the Stripe dashboard
```

* `POST /api/billing/checkout {plan}` — creates (once) and remembers the Stripe customer,
  opens a subscription Checkout session bound to the org via `client_reference_id` and
  `metadata[org_id]`/`metadata[plan]`.
* `POST /api/billing/portal` — Stripe customer portal for an org with a subscription.
* `POST /api/stripe/webhook` — verifies the `Stripe-Signature` header (HMAC-SHA256 over
  `t.payload`, 5-minute tolerance, implemented in `web/src/lib/stripe.ts` with no SDK
  dependency) and syncs `checkout.session.completed` plus subscription updates/cancellations
  into `organizations.plan / subscription_status / stripe_*`.

Register the webhook endpoint `{APP_URL}/api/stripe/webhook` with the three events above.

## Verification (round 2)

* **Web:** `tsc --noEmit` clean; `vitest` 27/27 (new: Stripe webhook signature — fresh,
  tampered, wrong-secret, stale and malformed headers); production `next build` includes
  the new `/dashboard/team`, `/dashboard/billing` pages and `/api/team`, `/api/billing/*`,
  `/api/stripe/webhook` routes.
* **Database:** `supabase/tests/10_queue_and_rls_test.sql` extended — personal-org
  creation on signup, org-member visibility (member sees the owner's brands and
  memberships but cannot write into a foreign org), trial→pro limits, lapsed-trial→free
  fallback, and active-subscription restore. Run with `bash scripts/test-db.sh`
  (needs Postgres/Docker, which this environment lacks).
* **Worker:** unchanged by design (150 tests still green; `REQUIRED_SCHEMA_VERSION` is now 4).
* **Not verified live:** real Stripe checkout/webhook round-trips and Supabase invite
  emails — exercise them in a staging project first.

Known limitations (deliberate, documented): a user active in several orgs sees the union
of their data and writes to their primary org; pipeline settings (`user_settings`) remain
per-user, so the owner's AI/Apify settings drive the worker regardless of who is logged
in; over-limit existing rows are grandfathered after a downgrade.

---

# Upgrade round 3 — TikTok publishing + self-uploaded videos

The third slice adds the platform ReelFlow scrapes from as a publishing destination, and
lets users feed the scheduler with their own uploads. Scraping TikTok profiles stays the
main pipeline; everything here plugs into the same queue, so scheduling is identical for
scraped and uploaded videos.

## 1. Migrate the database

Run `supabase/migrations/0005_tiktok_platform.sql` then `0006_self_upload_tiktok.sql`
(in that order — the first only extends the `platform` / `connection_kind` enums, which
PostgreSQL requires to commit before the values can be used; the second updates the
connections scope check, adds the `tiktok` column to `queue_view` and bumps
`app_meta.schema_version` to **5**). The worker refuses older schemas.

## 2. Publishing to TikTok

* New connection kind `tiktok` (per brand): secret `{refresh_token, client_key,
  client_secret}` from your own TikTok app (Content Posting API, `video.publish` scope).
  Access tokens last ~24h, so the publisher refreshes per publish; TikTok rotates refresh
  tokens and the publisher persists the new one back into the encrypted row
  (`ConnectionRepository.update_secret`, re-encrypted with the same connection id so the
  AAD binding stays intact; a failed persistence only logs a warning).
* `worker/reelflow_worker/publishers/tiktok.py`: refresh → publish init (FILE_UPLOAD plan,
  8 MiB chunks with Content-Range) → poll status until `SENT`/`PUBLISHED`. `external_id`
  is the `publish_id`; TikTok gives no public URL at post time, so `external_url` stays
  empty (like YouTube's unaudited case, check it in the TikTok app).
* Caveat (same shape as YouTube): apps that have not passed TikTok's audit can only post
  `SELF_ONLY` (private) — that is the default privacy level here until your app is
  audited. Opt a brand in by adding `tiktok` to its enabled platforms on the Brands page.

## 3. Self-uploaded videos

* `POST /api/uploads` (multipart: `account_id`, `file`, `title?`, `description?`):
  validates `.mp4/.mov/.webm` and the `UPLOAD_MAX_MB` cap (default 100 MB), uploads the
  file to the public Storage bucket under `<owner>/uploads/<uuid>.<ext>` with the service
  role, then creates the queue row with the same `enqueue_video` RPC the scraper uses
  (null profile / null TikTok id). If the enqueue fails the uploaded file is removed —
  no orphaned blobs.
* Scheduling is unchanged and shared: the upload window, daily cap, minimum gap and
  per-platform fan-out apply exactly as for scraped videos. Leave the description empty
  and the AI describe cycle fills it in like any other queued video.
* Download path: the worker detects direct media URLs (`is_direct_media` — storage URLs
  and `.mp4/.mov/.webm`) and streams them with plain HTTP instead of yt-dlp
  (`download_direct`, same 500 MB cap and cleanup semantics).
* Queue page: an "Upload your own video" card (brand, title, description, file picker)
  and a TikTok status chip per video, alongside the existing retry flow.

## Verification (round 3)

* **Worker:** `pytest` — 160 tests pass (10 new: TikTok happy path with token rotation,
  init/status/token-failure paths, factory validation, `is_direct_media`, direct download
  success/size-cap/HTTP-error, rotated-secret round-trip through the repository);
  `ruff` clean, `mypy --strict` clean (30 modules).
* **Web:** `tsc --noEmit` clean; `vitest` 27/27; production build includes `/api/uploads`
  and the updated queue page.
* **Database:** 0005/0006 are additive (enum values, a constraint rebuild, one view);
  add them to the `test-db.sh` checklist — the existing queue tests cover `enqueue_video`
  with null profiles, which is exactly the self-upload path.
* **Not verified live:** a real TikTok Content Posting publish (needs an audited app or
  acceptance of SELF_ONLY drafts), and a real large-file upload through the API route —
  both are mocked in tests by design. First real run: one brand, `run-once`, one upload.

---

# Upgrade round 4 — queue editing + post-publish analytics

The fourth slice closes the loop on content control and results: users can fix a video's
title/description (or drop it) before it publishes, and the worker snapshots view/like
counts from every platform so the dashboard shows real numbers.

## 1. Migrate the database

Run `supabase/migrations/0007_video_metrics.sql` — a `video_metrics` table keyed by
`(video_id, platform)` holding the latest `views / likes / comments / shares` plus
`fetched_at` (cascades on video delete), readable by owner and org members, written only
by the service role. Bumps `app_meta.schema_version` to **6**.

## 2. Queue editing

* `PATCH /api/queue {id, title?, description?}` — the database grant deliberately allows
  only these two columns; RLS scopes it to the org. `DELETE /api/queue?id=` removes a
  video (platform statuses cascade). `POST /api/queue` now also accepts `{video_id}` for
  retrying just that video's failed platforms (the route resolves the video's account and
  calls `retry_failed_uploads` with both).
* Queue page: pencil button opens inline title/description editing; trash button removes
  the video (with confirmation); the retry button now targets the single video.
* Note: edits apply to pending uploads; an already-published video keeps the caption it
  was published with (republishing is a deliberate non-goal).

## 3. Post-publish analytics

* New worker cycle `metrics` (`worker/reelflow_worker/analytics.py`, hourly by default):
  fetches stats for videos uploaded within `METRICS_MAX_AGE_DAYS` (default 30), in batches
  of `METRICS_BATCH` (default 100), and upserts the latest counts into `video_metrics`.
* Per platform: YouTube `videos.list?part=statistics` (50 ids per call, OAuth refresh);
  TikTok `/v2/video/query/` by publish ids (token refresh shared with the publisher via
  `refresh_access_token`); Instagram media node `like_count`/`comments_count`; Facebook
  video node with likes/comments summaries. Views are available for YouTube and TikTok;
  Meta's Graph API only exposes them through deeper insights endpoints, so those columns
  stay 0 for instagram/facebook (documented, not a bug).
* Grouping is per user + platform + brand; a missing connection skips the group, a failed
  fetch counts the group as failed and never stops the cycle.
* Dashboard: the Overview page gains **Views** and **Likes** stat cards (summed from the
  snapshots), and each queue row shows its views/likes chip once the worker has fetched
  them.

## Verification (round 4)

* **Worker:** `pytest` — 166 tests pass (6 new: metrics round-trip, missing-connection
  skip, fetch-failure isolation, missing external ids, select-shape/staleness filters,
  upsert row shape); `ruff` clean, `mypy --strict` clean (31 modules).
* **Web:** `tsc --noEmit` clean; `vitest` 27/27; production build green.
* **Not verified live:** real statistics pulls from the four platform APIs — all fetchers
  are injectable and mocked in tests. Run the worker once with a real uploaded video to
  see the first metrics land.

---

# Upgrade round 5 — production hardening + launch essentials

This completes the launch checklist: observability, storage hygiene, abuse control,
an audit trail, key rotation, self-serve GDPR tooling, a public status page and legal
pages.

## 1. Migrate the database

Run `supabase/migrations/0008_hardening.sql` (schema version **7**):

* `worker_status` — a one-row heartbeat written by every worker cycle pass; the dashboard
  overview and the public status page use its age as a **dead-man switch**.
* `public_status()` — anon-callable RPC exposing only the heartbeat age and schema
  version (no row data) for the status page.
* `audit_log` — append-only trail of sensitive actions (connections, team changes, video
  deletion, billing attempts, account deletion), readable by the org, written by the
  service role from `web/src/lib/audit.ts` (best effort, never blocks the user action).

## 2. Worker hardening

* **Heartbeat:** every scheduled job pass (and `run-once`) upserts `worker_status` via
  `hygiene.record_heartbeat` — a database outage only loses the heartbeat, never the cycle.
* **Storage hygiene:** a `hygiene` scheduler job (every `HYGIENE_POLL_SECONDS`, default 6 h)
  lists the `videos` bucket and deletes only what is provably unneeded: worker temp files
  (`<owner>/<video>.mp4`) whose video has no pending/uploading rows (crash residue), and
  self-uploads (`<owner>/uploads/…`) whose video row is gone or fully published — self
  uploads are the *source* of future retries, so they are never deleted while work remains.
  One broken object or a storage outage degrades to `failed` counts, never a crash.
* **ENCRYPTION_KEY rotation:** new `python -m reelflow_worker rotate-key` re-encrypts every
  stored credential with the current primary key (decrypting with the previous keys),
  reporting per-connection failures. Procedure: set the new key as `ENCRYPTION_KEY`, move
  the old one to `ENCRYPTION_KEY_PREVIOUS`, run `rotate-key`, then remove the old key.
* `Cipher.has_previous_keys` exposes the rotation state to the CLI.

## 3. Web hardening

* **Rate limiting:** `web/src/lib/rate-limit.ts` + middleware — 120 req/min per IP for
  `/api/*`, 20 req/min for the sensitive endpoints (`/api/uploads`, billing checkout and
  portal), 429 with `retry-after` when exceeded. In-memory fixed window per instance;
  swap in Redis behind the same interface for multi-instance deployments.
* **Audit trail:** connections created/deleted, team invites/removals, video deletions and
  billing checkout attempts are appended to `audit_log` with the acting user, target and
  non-secret details.
* **Dead-man switch in the dashboard:** the Overview page shows a warning banner when no
  worker has reported for more than 15 minutes (or never).

## 4. Launch essentials

* **Public status page** at `/status` (data from `/api/status` → `public_status()`):
  dashboard/API, database and worker components with the last-seen age; refreshes every
  30 s. No auth, no row data.
* **GDPR self-serve** on Settings → Danger zone:
  * `GET /api/gdpr/export` — every row the user owns (accounts, profiles, videos,
    statuses, runs, logs, connection metadata *without* secrets, memberships) as a JSON
    download;
  * `DELETE /api/gdpr/delete {confirm:"DELETE"}` — deletes the auth user; every FK
    cascades, so all data (including encrypted tokens) is gone; owned storage uploads are
    removed best-effort first, then the user is signed out.
* **Legal pages:** `/legal/privacy` and `/legal/terms` — solid placeholder texts (data
  collected, third parties, GDPR rights, content-rights responsibilities, billing terms)
  with an explicit note that the operator must replace the controller details before
  going live.
* **CI deploy gate:** the pipeline now builds the web and worker Docker images after all
  test jobs pass, and pushes them to GHCR on `main` — point your host (Render/Fly)
  at those images and run migrations (`supabase/migrations/*.sql` in order) as the
  deploy step.
* **Queue load test:** `scripts/load_test_queue.sql` — bulk-enqueues N videos, drains the
  queue through `claim_next_upload`/`mark_upload_result`, and asserts the invariants that
  matter under load (no duplicate claims, nothing lost). Run it against a throwaway
  database whenever the queue SQL changes.

## Deliberately not automated (documented)

* **2FA**: Supabase Auth supports TOTP MFA — enable it in the Supabase dashboard
  (Authentication → Providers/MFA) and add enrollment UI in a later pass; the session
  plumbing already supports it.
* **Centralized metrics/Sentry**: add a DSN to `next.config` / worker logging when you
  have an account; the structured logging + heartbeat + `/status` already cover the
  operator basics.
* **Email notifications**: Telegram is implemented; email (SMTP/Resend) is a notifier
  plugin away — the `Notifier` interface in `notify.py` is the seam.

## Verification (round 5)

* **Worker:** `pytest` — 175 tests pass (9 new hygiene tests: heartbeat upsert + failure
  tolerance, temp-file and upload cleanup rules, delete-failure resilience, no-storage
  noop); `ruff` clean, `mypy --strict` clean (32 modules).
* **Web:** `tsc --noEmit` clean; `vitest` 27/27; production build includes `/status`,
  `/legal/privacy`, `/legal/terms`, `/api/status`, `/api/gdpr/*`.
* **CI:** workflow extended with a Docker build/publish job gated on all test jobs.
* **Not verified live:** the load-test SQL (needs Postgres), the GHCR publish (needs
  GitHub), and Stripe/Sentry integrations. Everything else is covered by the suites.
