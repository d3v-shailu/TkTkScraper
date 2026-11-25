"""Instagram publisher (Reels) via the Instagram Content Publishing API.

Instagram only accepts a **public video URL**, so the video is first uploaded to
Supabase Storage by the caller and handed to this publisher as `public_url`.

Connection secret (encrypted): {"access_token"} - the Instagram Business token.
Connection metadata (non-secret): {"ig_user_id"}.

Flow: POST /{ig-user-id}/media (REELS) -> poll status_code=FINISHED ->
POST /{ig-user-id}/media_publish.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

import httpx

from ..errors import PublishError
from ..models import DownloadedVideo
from .base import PublishResult, parse_secret_json

GRAPH = "https://graph.facebook.com/v21.0"


class InstagramPublisher:
    platform = "instagram"

    def __init__(
        self,
        access_token: str,
        ig_user_id: str,
        public_url: str,
        *,
        timeout: float = 120.0,
        poll_seconds: float = 10.0,
        max_wait_seconds: float = 600.0,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._ig_user_id = ig_user_id
        self._public_url = public_url
        self._poll_seconds = poll_seconds
        self._max_wait_seconds = max_wait_seconds
        self._sleep = sleep
        self._client = httpx.Client(
            base_url=GRAPH,
            timeout=timeout,
            transport=transport,
            params={"access_token": access_token},
        )

    def close(self) -> None:
        self._client.close()

    def publish(self, video: DownloadedVideo, *, title: str, description: str) -> PublishResult:
        caption = f"{title}\n\n{description}".strip()[:2200]
        create = self._client.post(
            f"/{self._ig_user_id}/media",
            data={
                "media_type": "REELS",
                "video_url": self._public_url,
                "caption": caption,
                "share_to_feed": "true",
            },
        )
        if create.status_code >= 400:
            raise PublishError(f"instagram media create failed (HTTP {create.status_code})")
        try:
            creation_id = str(create.json().get("id") or "")
        except ValueError as exc:
            raise PublishError("instagram media create returned a non-JSON body") from exc
        if not creation_id:
            raise PublishError("instagram media create returned no id")
        self._wait_until_ready(creation_id)
        publish = self._client.post(
            f"/{self._ig_user_id}/media_publish", data={"creation_id": creation_id}
        )
        if publish.status_code >= 400:
            raise PublishError(f"instagram media_publish failed (HTTP {publish.status_code})")
        try:
            media_id = str(publish.json().get("id") or "")
        except ValueError as exc:
            raise PublishError("instagram media_publish returned a non-JSON body") from exc
        if not media_id:
            raise PublishError("instagram media_publish returned no id")
        return PublishResult(
            external_id=media_id, external_url=f"https://www.instagram.com/reel/{media_id}/"
        )

    def _wait_until_ready(self, creation_id: str) -> None:
        deadline = time.monotonic() + self._max_wait_seconds
        while True:
            response = self._client.get(
                f"/{creation_id}", params={"fields": "status_code,status"}
            )
            if response.status_code >= 400:
                raise PublishError(
                    f"instagram status check failed (HTTP {response.status_code})"
                )
            try:
                body = response.json()
            except ValueError as exc:
                raise PublishError("instagram status check returned a non-JSON body") from exc
            status = str(body.get("status_code") or "")
            if status == "FINISHED":
                return
            if status in ("ERROR", "EXPIRED"):
                message = str(body.get("status") or status)
                raise PublishError(f"instagram processing failed: {message}")
            if time.monotonic() > deadline:
                raise PublishError("instagram processing did not finish in time")
            self._sleep(self._poll_seconds)


def build_instagram(
    secret: str, metadata: dict[str, Any], public_url: str, **kwargs: Any
) -> InstagramPublisher:
    parsed = parse_secret_json(secret, platform="instagram", fields=("access_token",))
    ig_user_id = str(metadata.get("ig_user_id") or "")
    if not ig_user_id:
        raise ValueError("instagram connection metadata is missing: ig_user_id")
    return InstagramPublisher(parsed["access_token"], ig_user_id, public_url, **kwargs)
