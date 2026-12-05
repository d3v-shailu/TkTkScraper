"""Publisher factory: platform + decrypted connection -> ready publisher."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..errors import ReelflowError
from ..models import ConnectionSecret
from ..storage import SupabaseStorage
from .base import Publisher
from .facebook import FacebookPublisher
from .instagram import build_instagram
from .tiktok import build_tiktok
from .youtube import YouTubePublisher


class PublisherError(ReelflowError):
    """A platform connection is unusable for publishing."""


def build_publisher(
    platform: str,
    connection: ConnectionSecret,
    *,
    storage: SupabaseStorage | None = None,
    object_name: str = "",
    secret_saver: Callable[[str], None] | None = None,
) -> Publisher:
    """Instagram needs `storage` + `object_name` (it requires a public URL).

    TikTok rotates refresh tokens; pass `secret_saver` so new tokens are
    persisted back into the encrypted connection row.
    """
    secret = connection.reveal()
    metadata: dict[str, Any] = connection.metadata or {}
    try:
        if platform == "youtube":
            return YouTubePublisher.from_connection(secret, metadata)
        if platform == "facebook":
            return FacebookPublisher.from_connection(secret, metadata)
        if platform == "instagram":
            if storage is None or not object_name:
                raise PublisherError("instagram publishing requires Supabase Storage")
            return build_instagram(secret, metadata, storage.public_url(object_name))
        if platform == "tiktok":
            return build_tiktok(secret, metadata, secret_saver=secret_saver)
    except ValueError as exc:
        raise PublisherError(str(exc)) from exc
    raise PublisherError(f"unknown platform {platform!r}")
