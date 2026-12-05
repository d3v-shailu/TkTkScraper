"""Tests for the redacting log filter and the worker's health endpoints."""

from __future__ import annotations

import logging

from fastapi.testclient import TestClient

from reelflow_worker import __version__
from reelflow_worker.app import check_schema, create_app
from reelflow_worker.errors import ReelflowError
from reelflow_worker.logging_setup import RedactingFilter, setup_logging
from reelflow_worker.supabase_rest import SupabaseRest


# ---------------------------------------------------------------- redaction --
def redactor(*secrets: str) -> RedactingFilter:
    return RedactingFilter(secrets)


def test_literal_secrets_are_masked() -> None:
    r = redactor("super-secret-token-value")
    assert r.redact("token=super-secret-token-value end") == "token=[REDACTED] end"


def test_short_secrets_are_ignored() -> None:
    r = redactor("short")
    assert r.redact("short") == "short"


def test_known_token_shapes_are_masked() -> None:
    cases = [
        "sk-or-v1-abcdefghijklmnop123456",
        "nvapi-abcdefghijklmnop12345678",
        "apify_api_abcdefghijklmnop1234",
        "123456:AAE-xxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
        "bearer abcdefghijklmnopqrst1234",
        "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.SflKxwRJSMeKKF2QT4",
    ]
    r = redactor()
    for token in cases:
        assert "[REDACTED]" in r.redact(f"failed for {token}"), token
        assert token not in r.redact(f"failed for {token}")


def test_add_secret_masks_later_values() -> None:
    r = redactor()
    r.add_secret("later-secret-value")
    assert "later-secret-value" not in r.redact("x later-secret-value y")


def test_longest_secret_wins_over_substrings() -> None:
    r = redactor("abcdefgh", "abcdefgh12345678")
    assert r.redact("abcdefgh12345678") == "[REDACTED]"


def test_setup_logging_installs_single_handler_and_returns_filter() -> None:
    root = logging.getLogger()
    before = list(root.handlers)
    redactor = setup_logging("INFO", ["secret-value-12345"])
    try:
        assert len(root.handlers) == 1
        assert redactor.redact("secret-value-12345") == "[REDACTED]"
    finally:
        for h in list(root.handlers):
            root.removeHandler(h)
        for h in before:
            root.addHandler(h)


# ------------------------------------------------------------- health API ----
class FakeRest:
    """Stand-in for SupabaseRest; records the last select call."""

    def __init__(self, rows: list[dict] | None = None, error: Exception | None = None) -> None:
        self.rows = rows if rows is not None else [{"value": "6"}]
        self.error = error
        self.calls: list[dict] = []

    def select(self, table: str, **kwargs: object) -> list[dict]:
        self.calls.append({"table": table, **kwargs})
        if self.error:
            raise self.error
        return self.rows

    def close(self) -> None:  # pragma: no cover - interface parity
        pass


def make_settings_stub() -> object:  # app only needs a couple of fields
    from reelflow_worker.config import Settings

    return Settings(
        supabase_url="https://abcdxyz.supabase.co",
        supabase_service_role_key="s" * 40,
        encryption_key="AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=",
    )


def test_healthz_reports_version() -> None:
    client = TestClient(create_app(make_settings_stub(), db=FakeRest()))
    res = client.get("/healthz")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "version": __version__}


def test_readyz_ready_when_schema_current() -> None:
    db = FakeRest([{"value": "6"}])
    client = TestClient(create_app(make_settings_stub(), db=db))
    res = client.get("/readyz")
    assert res.status_code == 200
    assert res.json() == {"status": "ready", "schema_version": 6}
    assert db.calls and db.calls[0]["table"] == "app_meta"


def test_readyz_503_when_schema_missing() -> None:
    client = TestClient(create_app(make_settings_stub(), db=FakeRest([])))
    res = client.get("/readyz")
    assert res.status_code == 503
    assert "schema_version not found" in res.json()["reason"]


def test_readyz_503_when_schema_older() -> None:
    client = TestClient(create_app(make_settings_stub(), db=FakeRest([{"value": "1"}])))
    res = client.get("/readyz")
    assert res.status_code == 503
    assert "older than required" in res.json()["reason"]


def test_readyz_503_when_schema_not_a_number() -> None:
    client = TestClient(create_app(make_settings_stub(), db=FakeRest([{"value": "abc"}])))
    res = client.get("/readyz")
    assert res.status_code == 503
    assert "not a number" in res.json()["reason"]


def test_readyz_503_when_database_unreachable() -> None:
    class Broken(FakeRest):
        def select(self, table: str, **kwargs: object) -> list[dict]:
            raise ReelflowError("cannot reach Supabase: ConnectError")

    client = TestClient(create_app(make_settings_stub(), db=Broken()))
    res = client.get("/readyz")
    assert res.status_code == 503
    assert res.json()["status"] == "unavailable"


def test_check_schema_raises_when_row_missing() -> None:
    import pytest

    with pytest.raises(ReelflowError):
        check_schema(FakeRest([]))  # type: ignore[arg-type]
