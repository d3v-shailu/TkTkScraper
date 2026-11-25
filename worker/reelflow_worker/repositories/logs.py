"""Dashboard-visible activity log. Writing a log line must never break the pipeline."""

from __future__ import annotations

import logging
from typing import Any
from uuid import UUID

from ..errors import ReelflowError
from ..models import LogLevel, LogSource
from ..supabase_rest import SupabaseRest

log = logging.getLogger(__name__)


class ActivityLog:
    def __init__(self, db: SupabaseRest) -> None:
        self._db = db

    def write(
        self,
        user_id: UUID,
        level: LogLevel,
        source: LogSource,
        message: str,
        *,
        account_id: UUID | None = None,
        context: dict[str, Any] | None = None,
    ) -> None:
        row = {
            "user_id": str(user_id),
            "account_id": str(account_id) if account_id else None,
            "level": level,
            "source": source,
            "message": message[:2000] or "(empty)",
            "context": context or {},
        }
        try:
            self._db.insert("activity_logs", row)
        except ReelflowError as exc:  # logging is best-effort
            log.warning("could not write activity log: %s", exc)
