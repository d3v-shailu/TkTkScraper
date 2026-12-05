"""Tests for the connection health cycle: stale selection, marking, logging."""

from __future__ import annotations

from uuid import uuid4

from tests.helpers import FakeDb, encrypt_for
from reelflow_worker.config import Settings
from reelflow_worker.health import CheckResult, connections_cycle
from reelflow_worker.supabase_rest import SupabaseError

USER = "a0000000-0000-0000-0000-00000000000a"
ACCOUNT = "a1000000-0000-0000-0000-000000000001"
YT_CONN = "c0000000-0000-0000-0000-000000000001"

SECRET_JSON = '{"refresh_token":"r","client_id":"c","client_secret":"s"}'


def connection_row(kind: str = "youtube", *, ciphertext: str | None = None, **overridable: object) -> dict:
    row = {
        "id": YT_CONN, "user_id": USER, "account_id": ACCOUNT, "kind": kind,
        "label": "default", "secret_ciphertext": ciphertext or "", "metadata": {},
        "status": "connected", "last_checked_at": None,
    }
    row.update(overridable)
    return row


def make_db(make_settings, rows: list[dict]) -> tuple[FakeDb, Settings, list[dict]]:
    settings = make_settings()
    updates: list[dict] = []
    db = FakeDb({
        "select:connections": lambda kw: rows,
        "update:connections": lambda payload: updates.append(payload["values"]) or [],
        "insert:activity_logs": lambda rows_: [],
    })
    return db, settings, updates


def test_healthy_check_marks_connected(make_settings) -> None:
    settings = make_settings()
    ciphertext = encrypt_for(settings, YT_CONN, SECRET_JSON)
    db, settings, updates = make_db(make_settings, [connection_row(ciphertext=ciphertext)])
    counts = connections_cycle(
        settings, db, checker=lambda kind, secret, metadata: CheckResult(True)
    )
    assert counts == {"checked": 1, "healthy": 1, "failed": 0, "skipped": 0}
    assert updates[0]["status"] == "connected" and updates[0]["status_message"] is None
    assert updates[0]["last_checked_at"]


def test_rejected_credential_is_marked_error_and_logged(make_settings) -> None:
    settings = make_settings()
    ciphertext = encrypt_for(settings, YT_CONN, SECRET_JSON)
    db, settings, updates = make_db(make_settings, [connection_row(ciphertext=ciphertext)])
    counts = connections_cycle(
        settings, db,
        checker=lambda kind, secret, metadata: CheckResult(False, "token rejected"),
    )
    assert counts["failed"] == 1 and counts["healthy"] == 0
    assert updates[0]["status"] == "error" and updates[0]["status_message"] == "token rejected"


def test_transient_failure_keeps_the_connection_usable(make_settings) -> None:
    settings = make_settings()
    ciphertext = encrypt_for(settings, YT_CONN, SECRET_JSON)
    db, settings, updates = make_db(
        make_settings, [connection_row(ciphertext=ciphertext)]
    )
    counts = connections_cycle(
        settings, db,
        checker=lambda kind, secret, metadata: CheckResult(
            False, "network unreachable", transient=True
        ),
    )
    assert counts["skipped"] == 1 and counts["failed"] == 0
    assert updates[0]["status"] == "connected"  # unchanged
    assert updates[0]["status_message"] == "network unreachable"


def test_undecryptable_row_is_marked_error(make_settings) -> None:
    db, settings, updates = make_db(make_settings, [connection_row(ciphertext="v1.garbage")])
    counts = connections_cycle(settings, db, checker=lambda *a: CheckResult(True))
    assert counts["failed"] == 1
    assert updates[0]["status"] == "error" and "decrypt" in updates[0]["status_message"]


def test_uncheckable_kind_is_only_touched(make_settings) -> None:
    settings = make_settings()
    ciphertext = encrypt_for(settings, YT_CONN, "bot-token")
    db, settings, updates = make_db(
        make_settings, [connection_row(kind="telegram", ciphertext=ciphertext)]
    )
    calls: list[tuple] = []
    counts = connections_cycle(
        settings, db,
        checker=lambda kind, secret, metadata: calls.append((kind, secret)) or None,
    )
    assert counts["skipped"] == 1 and counts["checked"] == 0
    assert calls == [("telegram", "bot-token")]  # checker ran and returned None
    assert set(updates[0]) == {"last_checked_at"}  # touch only


def test_stale_filter_targets_connected_and_expired_rows(make_settings) -> None:
    db, settings, _ = make_db(make_settings, [])
    connections_cycle(settings, db, checker=lambda *a: None)
    select = [c for c in db.calls if c[0] == "select" and c[1] == "connections"][0]
    filters = select[2]["filters"]
    assert filters["status"] == "in.(connected,expired)"
    assert "last_checked_at.is.null" in filters["or"]


def test_crashing_checker_is_contained(make_settings) -> None:
    settings = make_settings()
    ciphertext = encrypt_for(settings, YT_CONN, SECRET_JSON)
    db, settings, updates = make_db(make_settings, [connection_row(ciphertext=ciphertext)])

    def boom(kind: str, secret: str, metadata: dict) -> CheckResult:
        raise SupabaseError("exploded")

    counts = connections_cycle(settings, db, checker=boom)
    assert counts["skipped"] == 1  # contained as a transient failure
    assert updates[0]["status"] == "connected"


def test_metadata_is_passed_to_checker(make_settings) -> None:
    settings = make_settings()
    ciphertext = encrypt_for(settings, YT_CONN, SECRET_JSON)
    seen: list[tuple[str, str, dict]] = []
    db, settings, _ = make_db(
        make_settings,
        [connection_row(ciphertext=ciphertext, metadata={"page_id": "123"})],
    )
    connections_cycle(
        settings, db, checker=lambda kind, secret, meta: seen.append((kind, secret, dict(meta))) or CheckResult(True)
    )
    assert seen == [("youtube", SECRET_JSON, {"page_id": "123"})]


def test_unknown_uuid_in_row_does_not_crash(make_settings) -> None:
    # defence against malformed rows: account_id is parsed lazily
    db, settings, _ = make_db(
        make_settings, [connection_row(kind="apify", ciphertext="v1.garbage")]
    )
    counts = connections_cycle(settings, db, checker=lambda *a: CheckResult(True))
    assert counts["failed"] == 1
