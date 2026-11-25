#!/usr/bin/env bash
# Run every Phase 1 check locally: database, worker, web.
set -euo pipefail
cd "$(dirname "$0")/.."

fail=0
step() { printf '\n=== %s ===\n' "$1"; }

step "database (SQL migrations + tests)"
bash scripts/test-db.sh || fail=1

step "worker (ruff + mypy + pytest)"
( cd worker \
  && pip install -e ".[dev]" -q \
  && ruff check . \
  && mypy reelflow_worker \
  && python -m pytest ) || fail=1

step "web (tsc + vitest + build)"
( cd web \
  && npm ci \
  && npx tsc --noEmit \
  && npx vitest run \
  && npm run build ) || fail=1

if [ "$fail" -eq 0 ]; then
  printf '\nAll checks passed.\n'
else
  printf '\nSome checks FAILED - see output above.\n' >&2
  exit 1
fi
