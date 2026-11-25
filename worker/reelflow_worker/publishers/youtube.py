"""YouTube publisher: OAuth refresh + resumable upload via the Data API v3.

Connection secret (encrypted): {"refresh_token", "client_id", "client_secret"}.
Connection metadata (non-secret): {"channel_title", ...} - optional display info.

As far as we know, uploads from unaudited Google Cloud projects can be forced
into private mode; that is a README-level caveat, not something the code can fix.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from typing import Any

import httpx

from ..errors import PublishError
from ..models import DownloadedVideo
from .base import PublishResult, parse_secret_json

log = logging.getLogger(__name__)

TOKEN_URL = "https://oauth2.googleapis.com/token"
UPLOAD_BASE = "https://www.googleapis.com/upload/youtube/v3/videos"


class YouTubePublisher:
    platform = "youtube"

    def __init__(
        self,
        refresh_token: str,
        client_id: str,
        client_secret: str,
        *,
        timeout: float = 600.0,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._refresh_token = refresh_token
        self._client_id = client_id
        self._client_secret = client_secret
        self._sleep = sleep
        self._client = httpx.Client(timeout=timeout, transport=transport)
        self._access_token: str | None = None
        self._token_expires_at = 0.0

    def close(self) -> None:
        self._client.close()

    @classmethod
    def from_connection(cls, secret: str, metadata: dict[str, Any]) -> YouTubePublisher:
        parsed = parse_secret_json(
            secret, platform="youtube", fields=("refresh_token", "client_id", "client_secret")
        )
        return cls(parsed["refresh_token"], parsed["client_id"], parsed["client_secret"])

    # ------------------------------------------------------------------ API ---
    def publish(self, video: DownloadedVideo, *, title: str, description: str) -> PublishResult:
        token = self._access_token_or_refresh()
        init = self._client.post(
            UPLOAD_BASE,
            params={"uploadType": "resumable", "part": "snippet,status"},
            headers={
                "Authorization": f"Bearer {token}",
                "X-Upload-Content-Length": str(video.size_bytes),
                "X-Upload-Content-Type": "video/mp4",
            },
            json={
                "snippet": {
                    "title": title[:100],
                    "description": description[:5000],
                    "categoryId": "22",  # People & Blogs
                },
                "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False},
            },
        )
        if init.status_code >= 400:
            raise PublishError(f"youtube upload init failed (HTTP {init.status_code})")
        session_url = init.headers.get("Location")
        if not session_url:
            raise PublishError("youtube upload init returned no session URL")
        with open(video.path, "rb") as fh:  # noqa: SIM115 - httpx streams from the handle
            put = self._client.put(
                session_url, content=fh, headers={"Content-Type": "video/mp4"}
            )
        if put.status_code >= 400:
            raise PublishError(f"youtube upload failed (HTTP {put.status_code})")
        try:
            body = put.json()
        except ValueError as exc:
            raise PublishError("youtube upload returned a non-JSON body") from exc
        video_id = str(body.get("id") or "")
        if not video_id:
            raise PublishError("youtube upload returned no video id")
        return PublishResult(
            external_id=video_id, external_url=f"https://youtu.be/{video_id}"
        )

    # ------------------------------------------------------------- internals --
    def _access_token_or_refresh(self) -> str:
        if self._access_token and time.monotonic() < self._token_expires_at:
            return self._access_token
        response = self._client.post(
            TOKEN_URL,
            data={
                "grant_type": "refresh_token",
                "refresh_token": self._refresh_token,
                "client_id": self._client_id,
                "client_secret": self._client_secret,
            },
        )
        if response.status_code >= 400:
            raise PublishError(f"youtube token refresh failed (HTTP {response.status_code})")
        try:
            body = response.json()
        except ValueError as exc:
            raise PublishError("youtube token endpoint returned a non-JSON body") from exc
        token = body.get("access_token")
        if not token:
            raise PublishError("youtube token endpoint returned no access_token")
        self._access_token = str(token)
        self._token_expires_at = time.monotonic() + max(60, int(body.get("expires_in", 3600)) - 60)
        return self._access_token
