# Contributing to ReelFlow

Thanks for considering a contribution! ReelFlow is a monorepo with three main parts:

| Path | What lives there |
|---|---|
| `supabase/` | Schema, migrations, RLS policies, SQL queue functions |
| `worker/` | Python worker (Apify scraping, AI descriptions, publishers, scheduler) |
| `web/` | Next.js dashboard (App Router, Tailwind v4, framer-motion) |

## Getting started

```bash
cp .env.example .env          # fill in your Supabase + encryption key (see CONFIGURATION.md)
cd worker && pip install -e ".[dev]"   # or use the project's documented setup
cd web && npm install
```

## Before you open a PR

Run the checks for the part you touched — CI runs all of them:

```bash
# worker
cd worker && ruff check . && mypy --strict . && pytest

# web
cd web && npm test && npm run build
```

## Ground rules

- **Never commit secrets.** Tokens, keys and `.env` files stay local. Test fixtures use
  obviously-dummy values only.
- **Secrets are encrypted at rest** (AES-256-GCM, `worker/reelflow_worker/crypto.py`).
  Any new code that stores credentials must go through the cipher, never plaintext columns.
- **The database owns queue semantics** (caps, gaps, ordering, retries). Don't move that
  logic into Python or the web app; extend the SQL functions instead.
- Keep the UI consistent with the glass design system in `web/src/app/globals.css`
  (`.glass`, `.btn-glass`, `.glass-input`, …) rather than one-off styles.

## Commit style

Short imperative subject, scope prefix when useful (`feat(web):`, `fix(worker):`, `chore:`).
