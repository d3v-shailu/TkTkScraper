"""Tests for worker hygiene: heartbeat and storage cleanup."""

from __future__ import annotations

import pytest

from tests.helpers import FakeDb
from reelflow_worker.config import Settings
from reelflow_worker.hygiene import record_heartbeat, storage_cleanup_cycle

TEMP_FILE = "a0000000-0000-0000-0000-00000000000a/00000000-0000-0000-0000-00000000000a.mp4"
UPLOAD_FILE = "a0000000-0000-0000-0000-00000000000a/uploads/abc.mp4"
OTHER_FILE = "a0000000-0000-0000-0000-00000000000a/notes.txt"

VIDEO = "00000000-0000-0000-0000-00000000000a"


class FakeStorage:
    def __init__(self, objects: list[dict], *, fail_delete: bool = False) -> None:
        self.objects = objects
        self.fail_delete = fail_delete
        self.deleted: list[str] = []

    def list_objects(self, *, prefix: str = "", limit: int = 1000) -> list[dict]:
        return self.objects

    def remove_objects(self, names: list[str]) -> None:
        if self.fail_delete:
            from reelflow_worker.storage import StorageError

            raise StorageError("storage down")
        self.deleted.extend(names)


@pytest.fixture
def make_db():
    def _make(routes: dict | None = None) -> FakeDb:
        base: dict = {
            "insert:worker_status": lambda rows: [],
            "select:video_platform_status": lambda kw: [],
            "select:videos": lambda kw: [],
            "insert:activity_logs": lambda rows: [],
        }
        base.update(routes or {})
        return FakeDb(base)

    return _make


def test_record_heartbeat_upserts(make_settings, make_db) -> None:
    db = make_db()
    record_heartbeat(db, "0.1.0")
    calls = [c for c in db.calls if c[0] == "insert" and c[1] == "worker_status"]
    assert calls and calls[0][2]["version"] == "0.1.0"


def test_record_heartbeat_never_raises(make_settings, make_db) -> None:
    def boom(rows: object) -> list:
        raise RuntimeError("db down")

    record_heartbeat(make_db({"insert:worker_status": boom}), "0.1.0")  # must not raise


def test_cleanup_deletes_finished_temp_files(make_settings, make_db) -> None:
    storage = FakeStorage([{"name": TEMP_FILE}])
    counts = storage_cleanup_cycle(
        make_settings(), make_db(), storage_factory=lambda: storage
    )
    assert counts["deleted"] == 1 and storage.deleted == [TEMP_FILE]


def test_cleanup_keeps_temp_files_of_active_uploads(make_settings, make_db) -> None:
    db = make_db({"select:video_platform_status": lambda kw: [{"video_id": VIDEO}]})
    storage = FakeStorage([{"name": TEMP_FILE}])
    counts = storage_cleanup_cycle(make_settings(), db, storage_factory=lambda: storage)
    assert counts["kept"] == 1 and storage.deleted == []


def test_cleanup_deletes_uploads_of_missing_videos(make_settings, make_db) -> None:
    # no matching video row -> orphaned upload -> deleted; unknown files stay
    storage = FakeStorage([{"name": UPLOAD_FILE}, {"name": OTHER_FILE}])
    counts = storage_cleanup_cycle(
        make_settings(), make_db(), storage_factory=lambda: storage
    )
    assert storage.deleted == [UPLOAD_FILE]
    assert counts["kept"] == 1


def test_cleanup_deletes_uploads_of_done_videos(make_settings, make_db) -> None:
    # video exists but every platform row is terminal (empty select) -> deletable
    db = make_db({"select:videos": lambda kw: [{"id": VIDEO}]})
    storage = FakeStorage([{"name": UPLOAD_FILE}])
    counts = storage_cleanup_cycle(make_settings(), db, storage_factory=lambda: storage)
    assert storage.deleted == [UPLOAD_FILE]


def test_cleanup_keeps_uploads_with_pending_work(make_settings, make_db) -> None:
    def vps_route(kw: dict) -> list[dict]:
        # first select (active set) wants video_id; the upload check wants status
        return [{"video_id": VIDEO}] if kw.get("columns") == "video_id" else [{"status": "pending"}]

    db = make_db({
        "select:videos": lambda kw: [{"id": VIDEO}],
        "select:video_platform_status": vps_route,
    })
    storage = FakeStorage([{"name": UPLOAD_FILE}])
    counts = storage_cleanup_cycle(make_settings(), db, storage_factory=lambda: storage)
    assert counts["kept"] == 1 and storage.deleted == []


def test_cleanup_survives_delete_failure(make_settings, make_db) -> None:
    storage = FakeStorage([{"name": TEMP_FILE}], fail_delete=True)
    counts = storage_cleanup_cycle(make_settings(), make_db(), storage_factory=lambda: storage)
    assert counts["failed"] == 1 and counts["deleted"] == 0


def test_cleanup_without_storage_is_a_noop(make_settings, make_db) -> None:
    counts = storage_cleanup_cycle(make_settings(), make_db(), storage_factory=lambda: None)
    assert counts == {"scanned": 0, "deleted": 0, "kept": 0, "failed": 0}
