"""Publisher interface shared by YouTube, Instagram and Facebook."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from ..models import DownloadedVideo


@dataclass(frozen=True)
class PublishResult:
    external_id: str
    external_url: str


class Publisher(Protocol):
    platform: str

    def publish(self, video: DownloadedVideo, *, title: str, description: str) -> PublishResult: ...


def parse_secret_json(secret: str, *, platform: str, fields: tuple[str, ...]) -> dict[str, Any]:
    """Connection secrets for OAuth platforms are stored as a JSON object."""
    import json

    try:
        parsed = json.loads(secret)
    except ValueError as exc:
        raise ValueError(f"{platform} connection secret must be a JSON object") from exc
    if not isinstance(parsed, dict):
        raise ValueError(f"{platform} connection secret must be a JSON object")
    missing = [f for f in fields if not parsed.get(f)]
    if missing:
        raise ValueError(f"{platform} connection secret is missing: {', '.join(missing)}")
    return parsed
