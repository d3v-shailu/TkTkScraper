"""Typed views of the rows and RPC results the worker deals with."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, SecretStr

Platform = Literal["youtube", "instagram", "facebook", "tiktok"]
UploadResult = Literal["uploaded", "failed", "skipped", "pending"]
ConnectionKind = Literal[
    "apify", "openrouter", "nvidia", "telegram", "youtube", "facebook", "instagram", "tiktok"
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


# ---------------------------------------------------------------- phase 2 ----
AccountRow = dict[str, Any]  # kept loose: schema columns evolve per phase


@dataclass(frozen=True)
class TikTokProfile:
    id: UUID
    user_id: UUID
    account_id: UUID
    username: str
    theme: str | None = None
    video_limit: int = 500
    active: bool = True
    initial_scraped: bool = False
    last_scraped_at: datetime | None = None


@dataclass(frozen=True)
class UserSettings:
    user_id: UUID
    ai_provider: Literal["openrouter", "nvidia"] = "openrouter"
    ai_primary_model: str | None = None
    ai_fallback_model: str | None = None
    ai_requests_per_minute: int = 20
    apify_actor_id: str = "clockworks~tiktok-scraper"
    scrape_interval_hours: int = 24
    notify_on_success: bool = True
    notify_on_failure: bool = True
    notify_summary: bool = True


@dataclass(frozen=True)
class Account:
    id: UUID
    user_id: UUID
    name: str
    timezone: str = "UTC"
    videos_per_day: int = 1
    posting_times: list[str] = field(default_factory=list)
    enabled_platforms: list[Platform] = field(
        default_factory=lambda: ["youtube", "instagram", "facebook"]
    )
    queue_mode: Literal["newest_first", "oldest_first"] = "newest_first"
    max_attempts: int = 5
    paused: bool = False


@dataclass(frozen=True)
class ScrapedItem:
    """One TikTok video as returned by the scraper actor."""

    tiktok_video_id: str | None
    video_url: str
    caption: str = ""


@dataclass(frozen=True)
class GeneratedMeta:
    title: str
    description: str


@dataclass(frozen=True)
class DownloadedVideo:
    path: str
    size_bytes: int


@dataclass(frozen=True)
class PublishOutcome:
    external_id: str
    external_url: str
