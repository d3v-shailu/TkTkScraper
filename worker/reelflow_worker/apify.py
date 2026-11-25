"""Apify TikTok scraper client.

Talks to the Apify API v2 with a per-user token stored in `connections`
(kind='apify', account-wide). The actor id is configurable per user
(`user_settings.apify_actor_id`, default `clockworks~tiktok-scraper`).

The item mapping is deliberately tolerant: community actors rename fields
between versions, so every field is read from a list of candidate keys and
items without a usable URL are reported as failures instead of crashing a run.
"""

from __future__ import annotations

import contextlib
import logging
import time
from collections.abc import Callable
from typing import Any

import httpx

from .errors import ReelflowError
from .models import ScrapedItem

log = logging.getLogger(__name__)

APIFY_API = "https://api.apify.com/v2"

_URL_KEYS = ("webVideoUrl", "url", "videoUrl", "shareUrl")
_ID_KEYS = ("id", "videoId", "tiktokId")
_CAPTION_KEYS = ("text", "desc", "caption", "description")


class ApifyError(ReelflowError):
    """The Apify run failed or timed out."""


def _first(item: dict[str, Any], keys: tuple[str, ...]) -> Any:
    for key in keys:
        value = item.get(key)
        if value:
            return value
    return None


class ApifyScraper:
    def __init__(
        self,
        token: str,
        *,
        timeout: float = 60.0,
        poll_seconds: float = 5.0,
        max_wait_seconds: float = 300.0,
        sleep: Callable[[float], None] = time.sleep,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._token = token
        self._poll_seconds = poll_seconds
        self._max_wait_seconds = max_wait_seconds
        self._sleep = sleep
        self._client = httpx.Client(
            base_url=APIFY_API, timeout=timeout, transport=transport,
            params={"token": token},
        )

    def close(self) -> None:
        self._client.close()

    # ------------------------------------------------------------------ API ---
    def scrape_profile(self, username: str, *, limit: int, actor_id: str) -> list[ScrapedItem]:
        """Run the actor for one profile and return mapped, URL-bearing items."""
        run_id = self._start_run(username, limit=limit, actor_id=actor_id)
        dataset_id = self._wait_for_run(run_id)
        raw = self._dataset_items(dataset_id, limit=limit)
        items: list[ScrapedItem] = []
        for entry in raw:
            if not isinstance(entry, dict):
                continue
            url = _first(entry, _URL_KEYS)
            if not url:
                continue
            video_id = _first(entry, _ID_KEYS)
            caption = _first(entry, _CAPTION_KEYS)
            items.append(
                ScrapedItem(
                    tiktok_video_id=str(video_id) if video_id else None,
                    video_url=str(url),
                    caption=str(caption) if caption else "",
                )
            )
        return items

    # ------------------------------------------------------------- internals --
    def _start_run(self, username: str, *, limit: int, actor_id: str) -> str:
        payload = {
            "profiles": [f"https://www.tiktok.com/@{username}"],
            "resultsPerPage": max(1, min(limit, 500)),
            "shouldDownloadVideos": False,
            "shouldDownloadCovers": False,
        }
        try:
            response = self._client.post(f"/acts/{actor_id}/runs", json=payload)
            response.raise_for_status()
            data = response.json().get("data", {})
            run_id = data.get("id")
            if not run_id:
                raise ApifyError("Apify did not return a run id")
            return str(run_id)
        except httpx.HTTPStatusError as exc:
            detail = ""
            with contextlib.suppress(ValueError):
                detail = str(exc.response.json().get("error", {}).get("message", ""))
            raise ApifyError(
                f"Apify rejected the run for @{username} (HTTP {exc.response.status_code}) {detail}"
            ) from exc
        except httpx.TransportError as exc:
            raise ApifyError(f"cannot reach Apify: {type(exc).__name__}") from exc

    def _wait_for_run(self, run_id: str) -> str:
        deadline = time.monotonic() + self._max_wait_seconds
        while True:
            try:
                response = self._client.get(f"/actor-runs/{run_id}")
                response.raise_for_status()
                data = response.json().get("data", {})
            except httpx.TransportError as exc:
                raise ApifyError(f"cannot reach Apify: {type(exc).__name__}") from exc
            status = data.get("status")
            if status in ("SUCCEEDED", "FAILED", "ABORTED", "TIMED-OUT"):
                if status != "SUCCEEDED":
                    raise ApifyError(f"Apify run {run_id} ended with status {status}")
                dataset_id = data.get("defaultDatasetId")
                if not dataset_id:
                    raise ApifyError(f"Apify run {run_id} has no default dataset")
                return str(dataset_id)
            if time.monotonic() > deadline:
                raise ApifyError(f"Apify run {run_id} did not finish within the wait limit")
            self._sleep(self._poll_seconds)

    def _dataset_items(self, dataset_id: str, *, limit: int) -> list[Any]:
        try:
            response = self._client.get(
                f"/datasets/{dataset_id}/items",
                params={"clean": "true", "limit": limit},
            )
            response.raise_for_status()
            data = response.json()
        except httpx.TransportError as exc:
            raise ApifyError(f"cannot reach Apify: {type(exc).__name__}") from exc
        if not isinstance(data, list):
            raise ApifyError("Apify dataset response was not a list")
        return data
