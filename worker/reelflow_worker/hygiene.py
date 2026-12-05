"""Worker hygiene: heartbeat (dead-man switch) and storage cleanup.

* `record_heartbeat` — every worker cycle pass upserts a single row into
  `worker_status`; the dashboard and /status use its age as a dead-man switch
  ("worker last seen N minutes ago").
* `storage_cleanup_cycle` — the `videos` bucket should only hold what is still
  needed:
    - `{owner}/{video_id}.mp4` worker temp files: deleted once the video has no
      pending/uploading platform rows (crash residue),
    - `{owner}/uploads/...` self-uploads: the video's *source*, deleted only
      when the video is fully done or gone (never while it can still be
      published or retried).
"""

from __future__ import annotations

import logging
import re
from typing import Any

from .config import Settings
from .errors import ReelflowError
from .storage import SupabaseStorage
from .supabase_rest import SupabaseRest, eq

log = logging.getLogger(__name__)

_TEMP_PATTERN = re.compile(r"^[0-9a-f-]{36}/([0-9a-f-]{36})\.mp4$")
_UPLOAD_PATTERN = re.compile(r"^([0-9a-f-]{36})/uploads/(.+)$")


def record_heartbeat(db: SupabaseRest, version: str) -> None:
    """Best-effort heartbeat; a failure must never break the cycle it follows."""
    try:
        db.insert(
            "worker_status",
            {"id": True, "heartbeat_at": _now_iso(), "version": version},
            upsert_on="id",
        )
    except Exception as exc:  # noqa: BLE001 - the heartbeat must never break a cycle
        log.warning("could not record worker heartbeat: %s", exc)


def _now_iso() -> str:
    from datetime import UTC, datetime

    return datetime.now(UTC).isoformat()


StorageFactory = Any  # callable returning SupabaseStorage | None


def storage_cleanup_cycle(
    settings: Settings,
    db: SupabaseRest,
    *,
    storage_factory: StorageFactory | None = None,
) -> dict[str, int]:
    """Remove bucket objects that are no longer needed; returns counts."""
    make_storage: StorageFactory = storage_factory or (
        lambda: SupabaseStorage(
            settings.supabase_url,
            settings.supabase_service_role_key.get_secret_value(),
            bucket=settings.storage_bucket,
        )
    )
    storage = make_storage()
    if storage is None:
        return {"scanned": 0, "deleted": 0, "kept": 0, "failed": 0}

    try:
        objects = storage.list_objects()
    except ReelflowError as exc:
        log.warning("storage cleanup could not list objects: %s", exc)
        return {"scanned": 0, "deleted": 0, "kept": 0, "failed": 1}

    counts = {"scanned": len(objects), "deleted": 0, "kept": 0, "failed": 0}
    # videos that still need their source/temp file
    active: set[str] = {
        str(row["video_id"])
        for row in db.select(
            "video_platform_status",
            columns="video_id",
            filters={"status": "in.(pending,uploading)"},
        )
    }

    to_delete: list[str] = []
    for obj in objects:
        name = str(obj.get("name") or "")
        temp = _TEMP_PATTERN.match(name)
        upload = _UPLOAD_PATTERN.match(name)
        try:
            if temp:
                if temp.group(1) in active:
                    counts["kept"] += 1
                else:
                    to_delete.append(name)
            elif upload:
                owner, object_name = upload.group(1), name
                if _video_is_done(db, owner, object_name):
                    to_delete.append(name)
                else:
                    counts["kept"] += 1
            else:
                counts["kept"] += 1
        except ReelflowError as exc:
            log.warning("storage cleanup check failed for %s: %s", name, exc)
            counts["failed"] += 1

    if to_delete:
        try:
            storage.remove_objects(to_delete)
            counts["deleted"] = len(to_delete)
        except ReelflowError as exc:
            log.warning("storage cleanup delete failed: %s", exc)
            counts["failed"] += len(to_delete)
    return counts


def _video_is_done(db: SupabaseRest, owner: str, object_name: str) -> bool:
    """A self-upload is disposable when no video row uses it any more, or when
    every platform row is in a terminal state (uploaded/skipped/failed)."""
    like = f"%{object_name}"
    rows = db.select(
        "videos",
        columns="id",
        filters={"user_id": eq(owner), "video_url": f"like.{like}"},
        limit=1,
    )
    if not rows:
        return True  # the row is gone; the file is orphaned
    video_id = str(rows[0]["id"])
    statuses = db.select(
        "video_platform_status",
        columns="status",
        filters={
            "video_id": eq(video_id),
            "status": "in.(pending,uploading)",
        },
        limit=1,
    )
    return len(statuses) == 0
