"""Tests for the upload cycle: window gating, claim, download, publish, marking."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import SecretStr

from tests.helpers import FakeDb, encrypt_for
from reelflow_worker.errors import PublishError
from reelflow_worker.models import ConnectionSecret, DownloadedVideo
from reelflow_worker.scheduler import run_all_cycles, upload_cycle

USER = "a0000000-0000-0000-0000-00000000000a"
ACCOUNT = "a1000000-0000-0000-0000-000000000001"
VIDEO = "00000000-0000-0000-0000-00000000000a"
YT_CONN = "c0000000-0000-0000-0000-000000000001"
IG_CONN = "c0000000-0000-0000-0000-000000000002"
FB_CONN = "c0000000-0000-0000-0000-000000000003"

ACCOUNT_ROW = {
    "id": ACCOUNT, "user_id": USER, "name": "Brand", "timezone": "UTC",
    "videos_per_day": 2, "posting_times": [], "enabled_platforms": ["youtube", "instagram", "facebook"],
    "queue_mode": "newest_first", "max_attempts": 5, "paused": False,
}


def claimed_rows(platforms: list[str]) -> list[dict]:
    return [
        {
            "video_id": VIDEO, "platform": p, "video_url": "https://tiktok.com/v/1",
            "title": "T", "description": "D", "attempts": 1, "queue_rank": 1024,
        }
        for p in platforms
    ]


def make_db(make_settings, *, can_upload: bool = True, claimed: list[dict] | None = None) -> tuple[FakeDb, object]:
    settings = make_settings()
    yt = encrypt_for(settings, YT_CONN, '{"refresh_token":"r","client_id":"c","client_secret":"s"}')
    ig = encrypt_for(settings, IG_CONN, '{"access_token":"ig-tok"}')
    fb = encrypt_for(settings, FB_CONN, '{"access_token":"fb-tok"}')
    routes = {
        "select:accounts": lambda kw: [dict(ACCOUNT_ROW)],
        "select:connections": lambda kw: [
            {"id": YT_CONN, "user_id": USER, "account_id": ACCOUNT, "kind": "youtube",
             "label": "default", "priority": 0, "secret_ciphertext": yt,
             "metadata": {}, "status": "connected"},
            {"id": IG_CONN, "user_id": USER, "account_id": ACCOUNT, "kind": "instagram",
             "label": "default", "priority": 0, "secret_ciphertext": ig,
             "metadata": {"ig_user_id": "ig-user"}, "status": "connected"},
            {"id": FB_CONN, "user_id": USER, "account_id": ACCOUNT, "kind": "facebook",
             "label": "default", "priority": 0, "secret_ciphertext": fb,
             "metadata": {"page_id": "page-1"}, "status": "connected"},
        ],
        "rpc:account_upload_window": lambda p: (
            {
                "uploads_today": 0, "last_uploaded_at": None,
                "next_allowed_at": None, "can_upload": can_upload,
            }
        ),
        "rpc:claim_next_upload": lambda p: claimed if claimed is not None else [],
        "rpc:mark_upload_result": lambda p: True,
        "select:user_settings": lambda kw: [],
        "insert:upload_runs": lambda rows: [],
        "update:upload_runs": lambda payload: [],
        "insert:activity_logs": lambda rows: [],
    }
    return FakeDb(routes), settings


def fake_downloader(tmp_path: Path):
    def download(url: str, video_id: str) -> DownloadedVideo:
        file = tmp_path / f"{video_id}.mp4"
        file.write_bytes(b"0" * 32)
        return DownloadedVideo(path=str(file), size_bytes=32)

    return download


def fake_publishers(record: list):
    def factory(platform, connection, storage, object_name):
        class P:
            platform_name = platform

            def publish(self, video, *, title, description):
                record.append((platform, title, description, object_name, storage is not None))
                from reelflow_worker.models import PublishOutcome

                return PublishOutcome(f"{platform}-1", f"https://{platform}.example/1")

        return P()

    return factory


def test_upload_cycle_publishes_all_platforms(make_settings, tmp_path) -> None:
    db, settings = make_db(make_settings, claimed=claimed_rows(["youtube", "instagram", "facebook"]))
    record: list = []
    storages = []

    def storage_factory():
        storages.append(True)
        from reelflow_worker.storage import SupabaseStorage

        class FakeStorage:
            def upload_file(self, path, object_name):
                record.append(("storage", object_name))
                return f"https://public/{object_name}"

            def close(self):
                pass

        return FakeStorage()

    totals = upload_cycle(
        settings, db,
        downloader=fake_downloader(tmp_path),
        publisher_factory=fake_publishers(record),
        storage_factory=storage_factory,
    )
    assert totals == {"accounts": 1, "uploaded": 3, "failed": 0, "skipped": 0}
    platforms = [r[0] for r in record if r[0] in ("youtube", "instagram", "facebook")]
    assert platforms == ["youtube", "instagram", "facebook"]
    assert ("storage", f"{USER}/{VIDEO}.mp4") in record  # instagram forced the upload
    marks = [c for c in db.calls if c[0] == "rpc" and c[1] == "mark_upload_result"]
    statuses = {c[2]["p_platform"]: c[2]["p_status"] for c in marks}
    assert statuses == {"youtube": "uploaded", "instagram": "uploaded", "facebook": "uploaded"}
    run_updates = [c for c in db.calls if c[0] == "update" and c[1] == "upload_runs"]
    assert run_updates[0][2]["values"]["status"] == "succeeded"
    # the downloaded file is cleaned up
    assert not list(tmp_path.glob("*.mp4"))


def test_upload_cycle_skipped_when_window_closed(make_settings, tmp_path) -> None:
    db, settings = make_db(make_settings, can_upload=False)
    totals = upload_cycle(
        settings, db, downloader=fake_downloader(tmp_path),
        publisher_factory=fake_publishers([]), storage_factory=lambda: None,
    )
    assert totals["uploaded"] == 0
    assert not any(c[0] == "rpc" and c[1] == "claim_next_upload" for c in db.calls)


def test_upload_cycle_marks_download_failure_for_all_platforms(make_settings, tmp_path) -> None:
    from reelflow_worker.errors import DownloadError

    db, settings = make_db(make_settings, claimed=claimed_rows(["youtube", "facebook"]))

    def broken_downloader(url: str, video_id: str) -> DownloadedVideo:
        raise DownloadError("yt-dlp failed")

    totals = upload_cycle(
        settings, db, downloader=broken_downloader,
        publisher_factory=fake_publishers([]), storage_factory=lambda: None,
    )
    assert totals["failed"] == 2
    marks = [c for c in db.calls if c[0] == "rpc" and c[1] == "mark_upload_result"]
    assert all(c[2]["p_status"] == "failed" for c in marks)
    assert any("yt-dlp failed" in (c[2].get("p_error") or "") for c in marks)


def test_upload_cycle_publish_failure_marks_failed(make_settings, tmp_path) -> None:
    db, settings = make_db(make_settings, claimed=claimed_rows(["youtube"]))

    def failing_factory(platform, connection, storage, object_name):
        class P:
            def publish(self, video, *, title, description):
                raise PublishError("quota exceeded")

        return P()

    totals = upload_cycle(
        settings, db, downloader=fake_downloader(tmp_path),
        publisher_factory=failing_factory, storage_factory=lambda: None,
    )
    assert totals == {"accounts": 1, "uploaded": 0, "failed": 1, "skipped": 0}
    run_updates = [c for c in db.calls if c[0] == "update" and c[1] == "upload_runs"]
    assert run_updates[0][2]["values"]["status"] == "failed"
    assert run_updates[0][2]["values"]["failed"] == 1
    marks = [c for c in db.calls if c[0] == "rpc" and c[1] == "mark_upload_result"]
    assert "quota exceeded" in marks[0][2]["p_error"]


def test_upload_cycle_skips_missing_connection(make_settings, tmp_path) -> None:
    db, settings = make_db(make_settings, claimed=claimed_rows(["youtube"]))
    # no youtube connection exists: the select returns only the other rows
    original_rows = db.routes["select:connections"](None)
    db.routes["select:connections"] = lambda kw: [
        r for r in original_rows if r["kind"] != "youtube"
    ]
    totals = upload_cycle(
        settings, db, downloader=fake_downloader(tmp_path),
        publisher_factory=fake_publishers([]), storage_factory=lambda: None,
    )
    assert totals["skipped"] == 1
    marks = [c for c in db.calls if c[0] == "rpc" and c[1] == "mark_upload_result"]
    assert marks[0][2]["p_status"] == "skipped"


def test_upload_cycle_paused_account_is_ignored(make_settings, tmp_path) -> None:
    db, settings = make_db(make_settings, claimed=claimed_rows(["youtube"]))
    db.routes["select:accounts"] = lambda kw: [dict(ACCOUNT_ROW, paused=True)]
    totals = upload_cycle(
        settings, db, downloader=fake_downloader(tmp_path),
        publisher_factory=fake_publishers([]), storage_factory=lambda: None,
    )
    assert totals["accounts"] == 0


def test_run_all_cycles_runs_everything_once(make_settings, tmp_path) -> None:
    settings = make_settings()
    empty = FakeDb({
        "select:accounts": lambda kw: [],
        "select:user_settings": lambda kw: [],
        "select:connections": lambda kw: [],
        "select:tiktok_profiles": lambda kw: [],
        "select:videos": lambda kw: [],
        "rpc:acquire_lease": lambda p: True,
        "rpc:release_lease": lambda p: None,
        "insert:activity_logs": lambda rows: [],
    })
    summary = run_all_cycles(settings, empty)
    assert set(summary) == {"scrape", "describe", "upload", "connections"}
