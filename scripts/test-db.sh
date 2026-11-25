#!/usr/bin/env bash
# Run the SQL test suite against a throwaway plain-Postgres database.
#
# Uses an existing server when PGHOST/PGUSER/PGPASSWORD are set (as in CI),
# otherwise starts a disposable docker container.
set -euo pipefail
cd "$(dirname "$0")/.."

PGHOST_DEFAULT=127.0.0.1
PGUSER_DEFAULT=postgres
PGPASSWORD_DEFAULT=postgres
PGPORT_DEFAULT=5432

container=""
cleanup() {
  if [ -n "$container" ]; then
    docker rm -f "$container" >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT

if [ -z "${PGHOST:-}" ]; then
  if ! command -v docker >/dev/null 2>&1; then
    echo "error: psql server not configured (set PGHOST/PGUSER/PGPASSWORD) and docker not found" >&2
    exit 2
  fi
  container="reelflow-testdb-$$"
  docker run -d --rm --name "$container" -e POSTGRES_PASSWORD="$PGPASSWORD_DEFAULT" -p "$PGPORT_DEFAULT":5432 postgres:16 >/dev/null
  # wait for readiness
  for _ in $(seq 1 30); do
    if docker exec "$container" pg_isready -U "$PGUSER_DEFAULT" >/dev/null 2>&1; then break; fi
    sleep 1
  done
  export PGHOST="$PGHOST_DEFAULT" PGUSER="$PGUSER_DEFAULT" PGPASSWORD="$PGPASSWORD_DEFAULT" PGPORT="$PGPORT_DEFAULT"
  RUNNER=(docker exec -i "$container" psql -U "$PGUSER_DEFAULT" -d "$PGUSER_DEFAULT" -v ON_ERROR_STOP=1 -q)
else
  RUNNER=(psql -v ON_ERROR_STOP=1 -q)
fi

DB="reelflow_test_$$"
"${RUNNER[@]}" -c "DROP DATABASE IF EXISTS $DB;"
"${RUNNER[@]}" -c "CREATE DATABASE $DB;"

PSQL="${RUNNER[*]}"
run() { echo "--- $1"; $PSQL -d "$DB" < "$1" >/dev/null; }

run supabase/tests/00_supabase_stub.sql
for f in supabase/migrations/*.sql; do run "$f"; done
for f in supabase/tests/1*.sql; do run "$f"; done

echo "SQL tests passed."
