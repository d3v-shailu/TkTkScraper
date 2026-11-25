"""Creating and finishing scrape/upload run rows (dashboard history)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from ..supabase_rest import SupabaseRest, eq


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _finish(
    db: SupabaseRest,
    table: str,
    run_id: UUID,
    *,
    status: str,
    error: str | None,
    extra: dict[str, Any],
) -> None:
    values: dict[str, Any] = {"status": status, "finished_at": _now(), **extra}
    if error:
        values["error"] = error[:500]
    db.update(table, values, filters={"id": eq(run_id)})


# ---------------------------------------------------------------- scrape -----
def start_scrape_run(db: SupabaseRest, user_id: UUID, profile_id: UUID, *, mode: str) -> UUID:
    """Insert a running scrape_run; a generated id is used so the caller owns the id."""
    run_id = uuid4()
    db.insert(
        "scrape_runs",
        {
            "id": str(run_id),
            "user_id": str(user_id),
            "tiktok_profile_id": str(profile_id),
            "mode": mode,
        },
    )
    return run_id


def finish_scrape_run(
    db: SupabaseRest,
    run_id: UUID,
    *,
    status: str,
    videos_found: int = 0,
    videos_new: int = 0,
    videos_failed: int = 0,
    error: str | None = None,
) -> None:
    _finish(
        db,
        "scrape_runs",
        run_id,
        status=status,
        error=error,
        extra={
            "videos_found": videos_found,
            "videos_new": videos_new,
            "videos_failed": videos_failed,
        },
    )


# ---------------------------------------------------------------- upload -----
def start_upload_run(db: SupabaseRest, user_id: UUID, account_id: UUID) -> UUID:
    run_id = uuid4()
    db.insert(
        "upload_runs",
        {"id": str(run_id), "user_id": str(user_id), "account_id": str(account_id)},
    )
    return run_id


def finish_upload_run(
    db: SupabaseRest,
    run_id: UUID,
    *,
    status: str,
    uploaded: int = 0,
    failed: int = 0,
    skipped: int = 0,
    error: str | None = None,
) -> None:
    _finish(
        db,
        "upload_runs",
        run_id,
        status=status,
        error=error,
        extra={"uploaded": uploaded, "failed": failed, "skipped": skipped},
    )
