"""Tests for the database-backed leases that guard the scrape cycle."""

from __future__ import annotations

from reelflow_worker.errors import SupabaseError
from reelflow_worker.leases import acquire_lease, release_lease
from reelflow_worker.scheduler import scrape_cycle

from tests.helpers import FakeDb


def test_acquire_lease_returns_rpc_result() -> None:
    db = FakeDb({"rpc:acquire_lease": lambda p: True})
    assert acquire_lease(db, "scrape_cycle", "worker-1", seconds=900) is True
    call = [c for c in db.calls if c[0] == "rpc"][0]
    assert call[1] == "acquire_lease"
    assert call[2] == {"p_name": "scrape_cycle", "p_owner": "worker-1", "p_seconds": 900}


def test_acquire_lease_false_when_held() -> None:
    db = FakeDb({"rpc:acquire_lease": lambda p: False})
    assert acquire_lease(db, "scrape_cycle", "worker-1", seconds=900) is False


def test_acquire_lease_fails_open_on_db_error() -> None:
    def boom(params: object) -> object:
        raise SupabaseError("database unreachable")

    db = FakeDb({"rpc:acquire_lease": boom})
    assert acquire_lease(db, "scrape_cycle", "worker-1", seconds=900) is True


def test_release_lease_swallows_db_error() -> None:
    def boom(params: object) -> object:
        raise SupabaseError("database unreachable")

    db = FakeDb({"rpc:release_lease": boom})
    release_lease(db, "scrape_cycle", "worker-1")  # must not raise


def test_scrape_cycle_skips_when_lease_is_held(make_settings) -> None:
    settings = make_settings()
    db = FakeDb({"rpc:acquire_lease": lambda p: False})
    totals = scrape_cycle(settings, db)
    assert totals == {"accounts": 0, "profiles": 0, "videos_new": 0}
    assert not [c for c in db.calls if c[0] == "select"]  # no work was started


def test_scrape_cycle_releases_the_lease(make_settings) -> None:
    settings = make_settings()
    db = FakeDb({
        "rpc:acquire_lease": lambda p: True,
        "rpc:release_lease": lambda p: None,
        "select:accounts": lambda kw: [],
    })
    scrape_cycle(settings, db)
    released = [c for c in db.calls if c[0] == "rpc" and c[1] == "release_lease"]
    assert len(released) == 1
