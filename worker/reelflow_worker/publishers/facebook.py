"""Facebook publisher: page video upload via the Graph API.

Connection secret (encrypted): {"access_token"} - a page token with publish scope.
Connection metadata (non-secret): {"page_id"}.
"""

from __future__ import annotations

import contextlib
from typing import Any

import httpx

from ..errors import PublishError
from ..models import DownloadedVideo
from .base import PublishResult, parse_secret_json

GRAPH = "https://graph.facebook.com/v21.0"


class FacebookPublisher:
    platform = "facebook"

    def __init__(
        self,
        access_token: str,
        page_id: str,
        *,
        timeout: float = 600.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._page_id = page_id
        self._client = httpx.Client(
            base_url=GRAPH,
            timeout=timeout,
            transport=transport,
            params={"access_token": access_token},
        )

    def close(self) -> None:
        self._client.close()

    @classmethod
    def from_connection(cls, secret: str, metadata: dict[str, Any]) -> FacebookPublisher:
        parsed = parse_secret_json(secret, platform="facebook", fields=("access_token",))
        page_id = str(metadata.get("page_id") or "")
        if not page_id:
            raise ValueError("facebook connection metadata is missing: page_id")
        return cls(parsed["access_token"], page_id)

    def publish(self, video: DownloadedVideo, *, title: str, description: str) -> PublishResult:
        with open(video.path, "rb") as fh:  # noqa: SIM115 - httpx reads the handle
            response = self._client.post(
                f"/{self._page_id}/videos",
                files={"source": (f"{video.path}", fh, "video/mp4")},
                data={"description": f"{title}\n\n{description}".strip()},
            )
        if response.status_code >= 400:
            detail = ""
            with contextlib.suppress(ValueError):
                detail = str(response.json().get("error", {}).get("message", ""))
            raise PublishError(
                f"facebook upload failed (HTTP {response.status_code}) {detail}".strip()
            )
        try:
            body = response.json()
        except ValueError as exc:
            raise PublishError("facebook upload returned a non-JSON body") from exc
        video_id = str(body.get("id") or body.get("video_id") or "")
        if not video_id:
            raise PublishError("facebook upload returned no video id")
        return PublishResult(
            external_id=video_id, external_url=f"https://www.facebook.com/{video_id}"
        )
