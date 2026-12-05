"""Tests for the metrics cycle: grouping, fetching, upserts, failure paths."""

from __future__ import annotations

from reelflow_worker.analytics import metrics_cycle
from reelflow_worker.config import Settings

from tests.helpers import FakeDb, encrypt_for

USER = "a0000000-0000-0000-0000-00000000000a"
ACCOUNT = "a1000000-0000-0000-0000-000000000001"
V1 = "00000000-0000-0000-0000-00000000000a"
V2 = "00000000-0000-0000-0000-00000000000b"
YT_CONN = "c0000000-0000-0000-0000-000000000001"

YT_SECRET = '{"refresh_token":"r","client_id":"c","client_secret":"s"}'


def uploaded_row(video_id: str, platform: str, external: str) -> dict:
    return {
        "video_id": video_id,
        "platform": platform,
        "external_id": external,
        "uploaded_at": "2026-01-01T00:00:00Z",
        "user_id": USER,
        "videos": {"account_id": ACCOUNT},
    }


def make_db(make_settings, rows: list[dict]) -> tuple[FakeDb, Settings, list[list[dict]]]:
    settings = make_settings()
    inserted: list[list[dict]] = []
    ciphertext = encrypt_for(settings, YT_CONN, YT_SECRET)
    db = FakeDb({
        "select:video_platform_status": lambda kw: rows,
        "select:connections": lambda kw: [
            {"id": YT_CONN, "user_id": USER, "account_id": ACCOUNT, "kind": "youtube",
             "label": "default", "priority": 0, "secret_ciphertext": ciphertext,
             "metadata": {}, "status": "connected"},
        ],
        "insert:video_metrics": lambda batch: inserted.append(batch) or [],
        "insert:activity_logs": lambda rows_: [],
    })
    return db, settings, inserted


def test_metrics_round_trip(make_settings) -> None:
    db, settings, inserted = make_db(
        make_settings,
        [uploaded_row(V1, "youtube", "yt-1"), uploaded_row(V2, "youtube", "yt-2")],
    )
    calls: list[tuple[str, int]] = []

    def fetcher(platform, secret, metadata, items):
        calls.append((platform, len(items)))
        return {
            v: {'views': 10, 'likes': 2, 'comments': 1}
            if isinstance(v, str)
            else {'views': 0, 'likes': 0, 'comments': 0}
            for v, _ in items
        }

    counts = metrics_cycle(settings, db, fetcher=fetcher)
    assert counts == {"found": 2, "updated": 2, "failed": 0, "skipped": 0}
    assert calls == [("youtube", 2)]
    batch = inserted[0]
    assert len(batch) == 2
    row = next(r for r in batch if r["video_id"] == V1)
    assert row["platform"] == "youtube" and row["views"] == 10 and row["likes"] == 2


def test_missing_connection_skips_group(make_settings) -> None:
    db, settings, inserted = make_db(
        make_settings, [uploaded_row(V1, "instagram", "ig-1")]
    )
    db.routes["select:connections"] = lambda kw: []
    counts = metrics_cycle(settings, db, fetcher=lambda *a: {})
    assert counts["skipped"] == 1 and counts["updated"] == 0
    assert inserted == []


def test_fetcher_failure_counts_all_items(make_settings) -> None:
    db, settings, inserted = make_db(
        make_settings, [uploaded_row(V1, "youtube", "yt-1"), uploaded_row(V2, "youtube", "yt-2")]
    )

    def boom(*args: object) -> dict:
        raise RuntimeError("platform down")

    counts = metrics_cycle(settings, db, fetcher=boom)
    assert counts["failed"] == 2 and counts["updated"] == 0
    assert inserted == []


def test_rows_without_external_id_are_ignored(make_settings) -> None:
    row = uploaded_row(V1, "youtube", "")
    db, settings, inserted = make_db(make_settings, [row])
    counts = metrics_cycle(
        settings, db, fetcher=lambda *a: {V1: {'views': 1, 'likes': 1, 'comments': 1}}
    )
    assert counts["found"] == 1 and counts["updated"] == 0


def test_stale_horizon_filter(make_settings) -> None:
    db, settings, inserted = make_db(make_settings, [])
    metrics_cycle(settings, db, fetcher=lambda *a: ({}))  # type: ignore[arg-type, return-value]
    select = [c for c in db.calls if c[0] == "select" and c[1] == "video_platform_status"][0]
    kw = select[2]
    assert kw["filters"]["status"] == "eq.uploaded"
    assert kw["filters"]["uploaded_at"].startswith("gte.")
    assert kw["limit"] == settings.metrics_batch


def test_upsert_batches_are_keyed(make_settings) -> None:
    db, settings, inserted = make_db(make_settings, [uploaded_row(V1, "youtube", "yt-1")])
    metrics_cycle(
        settings, db,
        fetcher=lambda *a: {V1: {'views': 5, 'likes': 4, 'comments': 3, 'shares': 2}},
    )
    assert inserted[0][0]["video_id"] == V1
    assert inserted[0][0]["shares"] == 2
    assert "fetched_at" in inserted[0][0]
