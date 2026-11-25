"""Typed views of the rows and RPC results the worker deals with."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, SecretStr

Platform = Literal["youtube", "instagram", "facebook"]
UploadResult = Literal["uploaded", "failed", "skipped", "pending"]
ConnectionKind = Literal[
    "apify", "openrouter", "nvidia", "telegram", "youtube", "facebook", "instagram"
]
LogLevel = Literal["debug", "info", "warn", "error"]
LogSource = Literal["scraper", "uploader", "ai", "notifier", "system", "web"]


class EnqueueResult(BaseModel):
    video_id: UUID
    inserted: bool
    queue_rank: int


class ClaimedUpload(BaseModel):
    video_id: UUID
    platform: Platform
    video_url: str
    title: str
    description: str
    attempts: int
    queue_rank: int


class UploadWindow(BaseModel):
    uploads_today: int
    last_uploaded_at: datetime | None
    next_allowed_at: datetime | None
    can_upload: bool


@dataclass(frozen=True)
class ConnectionSecret:
    """A decrypted credential. The value is hidden from repr/logs; call reveal() deliberately."""

    id: UUID
    kind: ConnectionKind
    label: str
    account_id: UUID | None
    metadata: dict[str, Any] = field(default_factory=dict)
    value: SecretStr = field(default_factory=lambda: SecretStr(""), repr=False)

    def reveal(self) -> str:
        return self.value.get_secret_value()
