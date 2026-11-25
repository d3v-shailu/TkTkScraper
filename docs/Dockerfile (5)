"""Command line: `python -m reelflow_worker <doctor|serve|gen-key>`."""

from __future__ import annotations

import argparse
import logging
import sys

from . import REQUIRED_SCHEMA_VERSION, __version__
from .app import check_schema, create_app
from .config import Settings, load_settings
from .crypto import generate_key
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="reelflow-worker")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor", help="verify configuration, encryption key and database")
    sub.add_parser("serve", help="run the worker (health endpoints; scheduler arrives in phase 2)")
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
    return doctor(settings) if args.command == "doctor" else serve(settings)


if __name__ == "__main__":
    raise SystemExit(main())
