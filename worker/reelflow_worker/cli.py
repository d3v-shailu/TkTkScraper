"""Command line: `python -m reelflow_worker <doctor|serve|run-once|rotate-key|gen-key>`."""

from __future__ import annotations

import argparse
import logging
import sys
from uuid import UUID

from . import REQUIRED_SCHEMA_VERSION, __version__
from .app import check_schema, create_app
from .config import Settings, load_settings
from .crypto import connection_aad, generate_key
from .errors import ConfigError, CryptoError, ReelflowError
from .logging_setup import setup_logging
from .supabase_rest import SupabaseRest

log = logging.getLogger("reelflow")


def _client(settings: Settings) -> SupabaseRest:
    return SupabaseRest(
        settings.supabase_url,
        settings.supabase_service_role_key.get_secret_value(),
        timeout=settings.request_timeout_seconds,
    )


def doctor(settings: Settings) -> int:
    """Check configuration, encryption and database. Prints a checklist; returns an exit code."""
    failures = 0

    def report(ok: bool, label: str, detail: str = "") -> None:
        nonlocal failures
        failures += 0 if ok else 1
        print(f"  [{'ok' if ok else 'FAIL'}] {label}{' - ' + detail if detail else ''}")

    print(f"ReelFlow worker {__version__}")
    report(True, "configuration loaded", f"worker id {settings.resolved_worker_id}")

    try:
        cipher = settings.build_cipher()
        probe = cipher.encrypt("probe", b"doctor")
        report(
            cipher.decrypt(probe, b"doctor") == "probe",
            "encryption round-trip",
            f"key id {cipher.active_key_id}",
        )
    except CryptoError as exc:
        report(False, "encryption round-trip", str(exc))

    db = _client(settings)
    try:
        version = check_schema(db)
        report(
            version >= REQUIRED_SCHEMA_VERSION,
            "database schema",
            f"v{version} (need v{REQUIRED_SCHEMA_VERSION}+)",
        )
        db.select("connections", columns="id", limit=1)
        report(True, "service role can read tables")
    except ReelflowError as exc:
        report(False, "database", str(exc))
    finally:
        db.close()

    print("All checks passed." if not failures else f"{failures} check(s) failed.")
    return 1 if failures else 0


def serve(settings: Settings) -> int:
    import uvicorn

    uvicorn.run(
        create_app(settings),
        host=settings.health_host,
        port=settings.health_port,
        log_level=settings.log_level.lower(),
        access_log=False,
    )
    return 0


def run_once(settings: Settings) -> int:
    """Run one pass of scrape -> describe -> upload; useful with cron or for testing."""
    import json

    from .hygiene import record_heartbeat
    from .scheduler import run_all_cycles

    db = _client(settings)
    try:
        summary = run_all_cycles(settings, db)
        record_heartbeat(db, __version__)
    finally:
        db.close()
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


def rotate_key(settings: Settings) -> int:
    """Re-encrypt every stored credential with the current ENCRYPTION_KEY.

    Run after moving the old key to ENCRYPTION_KEY_PREVIOUS and setting the new
    one as ENCRYPTION_KEY; afterwards the old key can be dropped from the env.
    """
    from .repositories.connections import ConnectionRepository

    cipher = settings.build_cipher()
    if not cipher.has_previous_keys:
        print(
            "No ENCRYPTION_KEY_PREVIOUS set - nothing to rotate. "
            "Set the new key as ENCRYPTION_KEY and move the old one to "
            "ENCRYPTION_KEY_PREVIOUS first."
        )
        return 1

    db = _client(settings)
    repo = ConnectionRepository(db, cipher)
    rotated = failed = 0
    try:
        rows = db.select("connections", columns="id,secret_ciphertext", order="created_at.asc")
        for row in rows:
            connection_id = str(row["id"])
            try:
                plaintext = repo.decrypt(row["secret_ciphertext"], UUID(connection_id))
                db.update(
                    "connections",
                    {"secret_ciphertext": cipher.encrypt(plaintext, connection_aad(connection_id))},
                    filters={"id": f"eq.{connection_id}"},
                )
                rotated += 1
            except Exception:  # noqa: BLE001 - report and continue
                log.exception("could not rotate connection %s", connection_id)
                failed += 1
    finally:
        db.close()
    print(f"rotated {rotated} connection(s); {failed} failure(s)")
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="reelflow-worker")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor", help="verify configuration, encryption key and database")
    sub.add_parser("serve", help="run the worker (health endpoints + scheduler)")
    sub.add_parser("run-once", help="run one pass of scrape/describe/upload and exit")
    sub.add_parser(
        "rotate-key", help="re-encrypt all stored credentials with the current ENCRYPTION_KEY"
    )
    sub.add_parser("gen-key", help="print a new random ENCRYPTION_KEY")
    args = parser.parse_args(argv)

    if args.command == "gen-key":
        print(generate_key())
        return 0

    try:
        settings = load_settings()
    except ConfigError as exc:
        print(exc, file=sys.stderr)
        return 2

    setup_logging(settings.log_level, settings.secret_values())
    if args.command == "run-once":
        return run_once(settings)
    if args.command == "rotate-key":
        return rotate_key(settings)
    return doctor(settings) if args.command == "doctor" else serve(settings)


if __name__ == "__main__":
    raise SystemExit(main())
