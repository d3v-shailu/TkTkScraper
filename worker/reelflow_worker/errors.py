"""Exception types. Messages never contain secrets."""

from __future__ import annotations


class ReelflowError(Exception):
    """Base class for all expected errors."""


class ConfigError(ReelflowError):
    """Invalid or missing configuration."""


class CryptoError(ReelflowError):
    """Encryption or decryption failed."""


class SupabaseError(ReelflowError):
    """The Supabase REST API returned an error (or could not be reached)."""
    def __init__(
        self,
        message: str,
        *,
        status: int | None = None,
        code: str | None = None,
        details: str | None = None,
        hint: str | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code
        self.details = details
        self.hint = hint

    def __str__(self) -> str:
        parts = [self.message]
        if self.code:
            parts.append(f"[{self.code}]")
        if self.status:
            parts.append(f"(HTTP {self.status})")
        return " ".join(parts)


class DownloadError(ReelflowError):
    """Fetching the video file (yt-dlp) failed."""


class PublishError(ReelflowError):
    """Uploading to a platform (YouTube / Instagram / Facebook) failed."""
