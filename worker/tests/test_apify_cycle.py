"""Tests for the Apify client and the scrape cycle."""

from __future__ import annotations

import httpx
import pytest
from reelflow_worker.apify import ApifyError, ApifyScraper
from reelflow_worker.scheduler import scrape_cycle

from tests.helpers import FakeDb, encrypt_for

USER = "a0000000-0000-0000-0000-00000000000a"
ACCOUNT = "a1000000-0000-0000-0000-000000000001"
PROFILE = "ca000000-0000-0000-0000-000000000001"
CONNECTION = "c0000000-0000-0000-0000-000000000001"

ACCOUNT_ROW = {
    "id": ACCOUNT, "user_id": USER, "name": "Brand", "timezone": "UTC",
    "videos_per_day": 2, "posting_times": [], "enabled_platforms": ["youtube"],
    "queue_mode": "newest_first", "max_attempts": 5, "paused": False,
}
PROFILE_ROW = {
    "id": PROFILE, "user_id": USER, "account_id": ACCOUNT, "username": "creator.one",
    "theme": "fitness", "video_limit": 100, "active": True,
    "initial_scraped": False, "last_scraped_at": None,
}


def apify_transport(handler):
    return httpx.MockTransport(handler)


def run_sequence(responses):
    """Handler that answers /acts/*/runs, then /actor-runs/*, then /datasets/*/items."""
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.startswith("/v2/acts/"):
            return httpx.Response(201, json={"data": {"id": "run-1", "defaultDatasetId": "ds-1"}})
        if path.startswith("/v2/actor-runs/"):
            n = calls["n"]
            calls["n"] += 1
            status = responses[n] if n < len(responses) else responses[-1]
            return httpx.Response(
                200, json={"data": {"status": status, "defaultDatasetId": "ds-1"}}
            )
        if path.startswith("/v2/datasets/"):
            return httpx.Response(200, json=[
                {"id": "7123", "text": "funny cat #pets", "webVideoUrl": "https://tiktok.com/@u/video/7123"},
                {"id": "7124", "text": "", "url": "https://tiktok.com/@u/video/7124"},
                {"text": "no url here"},  # dropped
                "not a dict",  # dropped
            ])
        raise AssertionError(f"unexpected path {path}")

    return handler


def test_scrape_profile_maps_items_and_drops_bad_rows(make_settings) -> None:
    scraper = ApifyScraper(
        "apify_token",
        transport=apify_transport(run_sequence(["RUNNING", "SUCCEEDED"])),
        sleep=lambda s: None,
    )
    items = scraper.scrape_profile("creator.one", limit=50, actor_id="clockworks~tiktok-scraper")
    assert [(i.tiktok_video_id, i.video_url) for i in items] == [
        ("7123", "https://tiktok.com/@u/video/7123"),
        ("7124", "https://tiktok.com/@u/video/7124"),
    ]
    assert items[0].caption == "funny cat #pets"


def test_scrape_profile_times_out_when_run_never_finishes(make_settings) -> None:
    scraper = ApifyScraper(
        "apify_token", transport=apify_transport(run_sequence(["RUNNING"])),
        poll_seconds=0.0, max_wait_seconds=0.0, sleep=lambda s: None,
    )
    with pytest.raises(ApifyError, match="did not finish"):
        scraper.scrape_profile("creator.one", limit=10, actor_id="actor")


def test_scrape_profile_reports_failed_run(make_settings) -> None:
    scraper = ApifyScraper("apify_token", transport=apify_transport(run_sequence(["FAILED"])))
    with pytest.raises(ApifyError, match="FAILED"):
        scraper.scrape_profile("creator.one", limit=10, actor_id="actor")


def test_scrape_profile_rejects_http_error(make_settings) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "invalid token"}})

    scraper = ApifyScraper("bad", transport=apify_transport(handler))
    with pytest.raises(ApifyError, match="401"):
        scraper.scrape_profile("creator.one", limit=10, actor_id="actor")


# ------------------------------------------------------------ scrape cycle ---
def make_db(make_settings) -> tuple[FakeDb, object]:
    settings = make_settings()
    token_cipher = encrypt_for(settings, CONNECTION, "apify-token-123")
    routes = {
        "select:accounts": lambda kw: [dict(ACCOUNT_ROW)],
        "select:user_settings": lambda kw: [{
            "user_id": USER, "ai_provider": "openrouter", "ai_primary_model": None,
            "ai_fallback_model": None, "ai_requests_per_minute": 20,
            "apify_actor_id": "clockworks~tiktok-scraper", "scrape_interval_hours": 24,
        }],
        "select:connections": lambda kw: [{
            "id": CONNECTION, "user_id": USER, "account_id": None, "kind": "apify",
            "label": "default", "priority": 0, "secret_ciphertext": token_cipher,
            "metadata": {}, "status": "connected",
        }],
        "select:tiktok_profiles": lambda kw: [dict(PROFILE_ROW)],
        "rpc:enqueue_video": lambda p: {
            "video_id": "00000000-0000-0000-0000-00000000000a",
            "inserted": True,
            "queue_rank": 1024,
        },
        "rpc:acquire_lease": lambda p: True,
        "rpc:release_lease": lambda p: None,
        "insert:scrape_runs": lambda rows: [],
        "update:scrape_runs": lambda payload: [],
        "update:tiktok_profiles": lambda payload: [],
        "insert:activity_logs": lambda rows: [],
    }
    return FakeDb(routes), settings


def test_scrape_cycle_enqueues_and_finishes(make_settings) -> None:
    db, settings = make_db(make_settings)
    seen_items = None

    class FakeScraper:
        def scrape_profile(self, username: str, *, limit: int, actor_id: str):
            nonlocal seen_items
            seen_items = (username, limit, actor_id)
            from reelflow_worker.models import ScrapedItem

            return [ScrapedItem("7123", "https://tiktok.com/v/7123", "cap")]

    totals = scrape_cycle(settings, db, scraper_factory=lambda token, actor: FakeScraper())
    assert totals == {"accounts": 1, "profiles": 1, "videos_new": 1}
    assert seen_items == ("creator.one", 100, "clockworks~tiktok-scraper")
    inserts = [c for c in db.calls if c[0] == "insert" and c[1] == "scrape_runs"]
    assert inserts and inserts[0][2]["mode"] == "initial"
    updates = [c for c in db.calls if c[0] == "update" and c[1] == "tiktok_profiles"]
    assert updates  # profile marked scraped


def test_scrape_cycle_skips_account_without_apify_token(make_settings) -> None:
    settings = make_settings()
    routes = {
        "select:accounts": lambda kw: [dict(ACCOUNT_ROW)],
        "select:user_settings": lambda kw: [{
            "user_id": USER, "ai_provider": "openrouter", "ai_primary_model": None,
            "ai_fallback_model": None, "ai_requests_per_minute": 20,
            "apify_actor_id": "a", "scrape_interval_hours": 24,
        }],
        "select:connections": lambda kw: [],
        "select:tiktok_profiles": lambda kw: [dict(PROFILE_ROW)],
        "rpc:acquire_lease": lambda p: True,
        "rpc:release_lease": lambda p: None,
        "insert:activity_logs": lambda rows: [],
    }
    db = FakeDb(routes)
    totals = scrape_cycle(settings, db, scraper_factory=lambda t, a: None)
    assert totals["profiles"] == 0
    warns = [c for c in db.calls if c[0] == "insert" and c[1] == "activity_logs"]
    assert warns and "no Apify token" in warns[0][2]["message"]


def test_scrape_cycle_records_failed_run(make_settings) -> None:
    db, settings = make_db(make_settings)

    class BrokenScraper:
        def scrape_profile(self, username: str, *, limit: int, actor_id: str):
            raise ApifyError("boom")

    totals = scrape_cycle(settings, db, scraper_factory=lambda token, actor: BrokenScraper())
    assert totals["videos_new"] == 0
    updates = [c for c in db.calls if c[0] == "update" and c[1] == "scrape_runs"]
    assert updates and updates[0][2]["values"]["status"] == "failed"
    assert "boom" in updates[0][2]["values"]["error"]


def test_scrape_cycle_incremental_uses_smaller_limit(make_settings) -> None:
    db, settings = make_db(make_settings)
    row = dict(PROFILE_ROW, initial_scraped=True, last_scraped_at="2026-01-01T00:00:00Z")
    db.routes["select:tiktok_profiles"] = lambda kw: [row]
    seen_limit = []

    class FakeScraper:
        def scrape_profile(self, username: str, *, limit: int, actor_id: str):
            seen_limit.append(limit)
            return []

    scrape_cycle(settings, db, scraper_factory=lambda token, actor: FakeScraper())
    assert seen_limit == [30]
    inserts = [c for c in db.calls if c[0] == "insert" and c[1] == "scrape_runs"]
    assert inserts[0][2]["mode"] == "incremental"
