"""Queue operations. Thin wrappers over the SQL functions in supabase/migrations/0002."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from ..errors import SupabaseError
from ..models import ClaimedUpload, EnqueueResult, Platform, UploadResult, UploadWindow
from ..supabase_rest import SupabaseRest


def _rows(data: Any) -> list[dict[str, Any]]:
    if data is None:
        return []
    if isinstance(data, dict):
        return [data]
    if isinstance(data, list):
        return [r for r in data if isinstance(r, dict)]
    raise SupabaseError("unexpected RPC response shape")


class QueueRepository:
    def __init__(self, db: SupabaseRest) -> None:
        self._db = db

    def enqueue_video(
        self,
        *,
        user_id: UUID,
        account_id: UUID,
        video_url: str,
        title: str = "",
        description: str = "",
        tiktok_profile_id: UUID | None = None,
        tiktok_video_id: str | None = None,
    ) -> EnqueueResult:
        """Add a video to the queue; returns inserted=False if it already exists."""
        rows = _rows(
            self._db.rpc(
                "enqueue_video",
                {
                    "p_user_id": str(user_id),
                    "p_account_id": str(account_id),
                    "p_tiktok_profile_id": str(tiktok_profile_id) if tiktok_profile_id else None,
                    "p_tiktok_video_id": tiktok_video_id,
                    "p_video_url": video_url,
                    "p_title": title,
                    "p_description": description,
                },
            )
        )
        if not rows:
            raise SupabaseError("enqueue_video returned no row")
        return EnqueueResult.model_validate(rows[0])

    def claim_next_upload(
        self, account_id: UUID, platforms: list[Platform] | None = None
    ) -> list[ClaimedUpload]:
        """Claim the next video needing work; empty list when the queue has nothing to do."""
        rows = _rows(
            self._db.rpc(
                "claim_next_upload",
                {"p_account_id": str(account_id), "p_platforms": platforms},
            )
        )
        return [ClaimedUpload.model_validate(r) for r in rows]

    def mark_result(
        self,
        video_id: UUID,
        platform: Platform,
        status: UploadResult,
        *,
        external_id: str | None = None,
        external_url: str | None = None,
        error: str | None = None,
    ) -> bool:
        changed = self._db.rpc(
            "mark_upload_result",
            {
                "p_video_id": str(video_id),
                "p_platform": platform,
                "p_status": status,
                "p_external_id": external_id,
                "p_external_url": external_url,
                "p_error": error,
            },
        )
        return bool(changed)

    def reset_stale(self, older_than_minutes: int = 30) -> int:
        count = self._db.rpc(
            "reset_stale_uploads", {"p_older_than": f"{int(older_than_minutes)} minutes"}
        )
        return int(count or 0)

    def retry_failed(self, account_id: UUID, video_id: UUID | None = None) -> int:
        count = self._db.rpc(
            "retry_failed_uploads",
            {"p_account_id": str(account_id), "p_video_id": str(video_id) if video_id else None},
        )
        return int(count or 0)

    def upload_window(self, account_id: UUID, now: datetime | None = None) -> UploadWindow:
        params: dict[str, Any] = {"p_account_id": str(account_id)}
        if now is not None:
            params["p_now"] = now.isoformat()
        rows = _rows(self._db.rpc("account_upload_window", params))
        if not rows:
            raise SupabaseError("account_upload_window returned no row")
        return UploadWindow.model_validate(rows[0])
