"""TikTok publisher via the Content Posting API (direct post, FILE_UPLOAD).

Connection secret (encrypted): {"refresh_token", "client_key", "client_secret"} —
access tokens live only ~24h, so they are refreshed per publish. TikTok rotates
refresh tokens: when the token endpoint returns a new one, `secret_saver`
persists it back into the encrypted connection row.

Connection metadata (non-secret): {"tiktok_username"} (optional, display only).

Flow: refresh token -> POST /v2/post/publish/video/init/ (FILE_UPLOAD plan) ->
PUT the video in chunks to the returned upload_url -> poll
/v2/post/publish/status/fetch/ until SENT/PUBLISHED or FAILED.

Caveat (like YouTube): apps that have not passed TikTok's audit can only post
with `SELF_ONLY` privacy — the video lands as private/draft until TikTok
audits the app. That is the default privacy level here.
"""

from __future__ import annotations

import json
import math
import time
from collections.abc import Callable
from typing import Any

import httpx

from ..errors import PublishError
from ..models import DownloadedVideo
from .base import PublishResult, parse_secret_json

API = "https://open.tiktokapis.com"
CHUNK_SIZE = 8 * 1024 * 1024  # 8 MiB; the API accepts chunks up to 64 MiB
_TERMINAL_OK = ("PUBLISHED", "SENT")


def refresh_access_token(
    client_key: str,
    client_secret: str,
    refresh_token: str,
    *,
    post: Callable[..., httpx.Response] | None = None,
    timeout: float = 30.0,
) -> tuple[str, str]:
    """Exchange a refresh token for an access token; returns (access, new_refresh).

    TikTok rotates refresh tokens: the new one must be persisted by the caller
    (or deliberately dropped — the old one may stop working).
    """
    response = (post or httpx.post)(
        f"{API}/v2/oauth/token/",
        data={
            "client_key": client_key,
            "client_secret": client_secret,
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
        },
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=timeout,
    )
    if response.status_code >= 400:
        raise PublishError(f"tiktok token refresh failed (HTTP {response.status_code})")
    try:
        body = response.json()
    except ValueError as exc:
        raise PublishError("tiktok token refresh returned a non-JSON body") from exc
    token = str(body.get("access_token") or "")
    if not token:
        raise PublishError("tiktok token refresh returned no access_token")
    return token, str(body.get("refresh_token") or "")


class TikTokPublisher:
    platform = "tiktok"

    def __init__(
        self,
        client_key: str,
        client_secret: str,
        refresh_token: str,
        *,
        secret_saver: Callable[[str], None] | None = None,
        privacy_level: str = "SELF_ONLY",
        timeout: float = 120.0,
        poll_seconds: float = 10.0,
        max_wait_seconds: float = 600.0,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        post: Callable[..., httpx.Response] | None = None,
    ) -> None:
        self._client_key = client_key
        self._client_secret = client_secret
        self._refresh_token = refresh_token
        self._secret_saver = secret_saver
        self._privacy_level = privacy_level
        self._poll_seconds = poll_seconds
        self._max_wait_seconds = max_wait_seconds
        self._sleep = sleep
        self._client = httpx.Client(base_url=API, timeout=timeout, transport=transport)
        self._post = post or self._client.post

    def close(self) -> None:
        self._client.close()

    def publish(self, video: DownloadedVideo, *, title: str, description: str) -> PublishResult:
        access_token = self._access_token()
        publish_id = self._init_and_upload(video, title or "Video", description, access_token)
        self._wait_until_processed(publish_id, access_token)
        return PublishResult(external_id=publish_id, external_url="")

    # ---- internals ----------------------------------------------------------------
    def _access_token(self) -> str:
        """Refresh the user token; persist a rotated refresh token when one arrives."""
        token, new_refresh = refresh_access_token(
            self._client_key,
            self._client_secret,
            self._refresh_token,
            post=self._post,
        )
        if new_refresh and new_refresh != self._refresh_token and self._secret_saver:
            self._refresh_token = new_refresh
            self._secret_saver(self._secret_json())
        return token

    def _secret_json(self) -> str:
        return json.dumps(
            {
                "refresh_token": self._refresh_token,
                "client_key": self._client_key,
                "client_secret": self._client_secret,
            }
        )

    def _init_and_upload(
        self, video: DownloadedVideo, title: str, description: str, access_token: str
    ) -> str:
        size = video.size_bytes
        chunk_count = max(1, math.ceil(size / CHUNK_SIZE))
        init = self._post(
            f"{API}/v2/post/publish/video/init/",
            json={
                "post_info": {
                    "title": f"{title}\n\n{description}".strip()[:4000],
                    "privacy_level": self._privacy_level,
                },
                "source_info": {
                    "source": "FILE_UPLOAD",
                    "video_size": size,
                    "chunk_size": min(CHUNK_SIZE, size),
                    "total_chunk_count": chunk_count,
                },
            },
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if init.status_code >= 400:
            raise PublishError(f"tiktok publish init failed (HTTP {init.status_code})")
        try:
            body = init.json()
        except ValueError as exc:
            raise PublishError("tiktok publish init returned a non-JSON body") from exc
        error = body.get("error") or {}
        if error.get("code") not in (None, "ok"):
            raise PublishError(f"tiktok publish init failed: {error.get('message')}")
        data = body.get("data") or {}
        publish_id = str(data.get("publish_id") or "")
        upload_url = str(data.get("upload_url") or "")
        if not publish_id or not upload_url:
            raise PublishError("tiktok publish init returned no publish_id/upload_url")
        self._upload_chunks(video, upload_url, chunk_count)
        return publish_id

    def _upload_chunks(self, video: DownloadedVideo, upload_url: str, chunk_count: int) -> None:
        content = read_video_bytes(video.path)
        for index in range(chunk_count):
            start = index * CHUNK_SIZE
            chunk = content[start : start + CHUNK_SIZE]
            response = self._post(
                upload_url,
                content=chunk,
                headers={
                    "Content-Range": f"bytes {start}-{start + len(chunk) - 1}/{video.size_bytes}",
                    "Content-Type": "video/mp4",
                },
            )
            if response.status_code >= 400:
                raise PublishError(
                    f"tiktok chunk upload {index + 1}/{chunk_count} "
                    f"failed (HTTP {response.status_code})"
                )
            # a short pacing pause between chunks keeps the API happy
            if index < chunk_count - 1:
                self._sleep(0.2)

    def _wait_until_processed(self, publish_id: str, access_token: str) -> None:
        deadline = time.monotonic() + self._max_wait_seconds
        while True:
            response = self._post(
                f"{API}/v2/post/publish/status/fetch/",
                json={"publish_id": publish_id},
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if response.status_code >= 400:
                raise PublishError(f"tiktok status check failed (HTTP {response.status_code})")
            try:
                body = response.json()
            except ValueError as exc:
                raise PublishError("tiktok status check returned a non-JSON body") from exc
            status = str((body.get("data") or {}).get("status") or "")
            if status in _TERMINAL_OK:
                return
            if status == "FAILED":
                reason = str((body.get("data") or {}).get("fail_reason") or "unknown reason")
                raise PublishError(f"tiktok publishing failed: {reason}")
            if time.monotonic() > deadline:
                raise PublishError("tiktok processing did not finish in time")
            self._sleep(self._poll_seconds)


def read_video_bytes(path: str) -> bytes:
    """Read the video file once; TikTok FILE_UPLOAD needs the raw bytes."""
    with open(path, "rb") as handle:
        return handle.read()


def build_tiktok(
    secret: str,
    metadata: dict[str, Any],
    *,
    secret_saver: Callable[[str], None] | None = None,
    **kwargs: Any,
) -> TikTokPublisher:
    parsed = parse_secret_json(
        secret, platform="tiktok", fields=("refresh_token", "client_key", "client_secret")
    )
    return TikTokPublisher(
        parsed["client_key"],
        parsed["client_secret"],
        parsed["refresh_token"],
        secret_saver=secret_saver,
        **kwargs,
    )
