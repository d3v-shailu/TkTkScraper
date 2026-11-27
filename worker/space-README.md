---
title: ReelFlow Worker
emoji: 🎬
colorFrom: blue
colorTo: purple
sdk: docker
app_port: 8080
pinned: false
---

# ReelFlow Worker (Hugging Face Space)

Background worker for TikTokUploader: polls Supabase for pending jobs and runs
the scrape → describe → upload pipeline. Deployed as a Docker Space so it can
run 24/7 without a credit card.

## Setup (one-time)

1. Create a Space at huggingface.co → New Space → **Docker** SDK (blank template).
2. Push this `worker/` folder to the Space repo (`main` branch):
   ```bash
   git clone https://huggingface.co/spaces/YOUR_USERNAME/YOUR_SPACE
   cd YOUR_SPACE
   # copy the contents of worker/ here, and rename space-README.md to README.md
   git add . && git commit -m "Deploy worker" && git push
   ```
3. In Space → **Settings → Variables and secrets**, add:
   | Name | Value |
   |---|---|
   | `SUPABASE_URL` | your Supabase project URL |
   | `SUPABASE_SERVICE_ROLE_KEY` | service_role key (set as **secret**) |
   | `ENCRYPTION_KEY` | same key as the web app (set as **secret**) |
   | `SCHEDULER_ENABLED` | `true` |
4. The Space restarts automatically when you change variables.

## Keeping it awake

Free Spaces sleep after ~48h without inbound HTTP traffic. Point a free
monitor (cron-job.org, UptimeRobot) at `https://YOUR_USERNAME-YOUR_SPACE.hf.space/healthz`
every 10–25 minutes to keep the scheduler running.

## Health endpoints

- `GET /healthz` — process is up
- `GET /readyz` — Supabase reachable

Logs: Space → Logs tab.
