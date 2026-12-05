"""Post-publish analytics: pull view/like/comment/share counts for uploaded
videos and snapshot them into `video_metrics` (latest values per platform).

Per platform:

* youtube    - refresh grant -> videos.list?part=statistics (batched, 50 ids)
* tiktok     - refresh grant -> /v2/video/query/ with the publish ids
* instagram  - Graph API media node: like_count, comments_count (no views)
* facebook   - Graph API video node with likes/comments summaries (no views)

Only recent uploads are fetched (`metrics_max_age_days`), in small batches
(`metrics_batch`), on the `metrics` scheduler cadence. A missing connection or
a failed fetch skips that group; one broken platform never stops the cycle.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import UUID

import httpx

from .config import Settings
from .publishers.tiktok import refresh_access_token
from .repositories.connections import ConnectionRepository
from .repositories.logs import ActivityLog
from .supabase_rest import SupabaseRest, eq

log = logging.getLogger(__name__)

Counts = dict[str, int]  # {views, likes, comments, shares}
# (platform, revealed secret, metadata, [(video_id, external_id)]) -> {video_id: counts}
Fetcher = Callable[[str, str, dict[str, Any], list[tuple[str, str]]], dict[str, Counts]]

_SELECT_COLUMNS = "video_id,platform,external_id,uploaded_at,user_id,videos(account_id)"
_BATCH_IDS = 50


def _counts(views: int, likes: int, comments: int, shares: int = 0) -> Counts:
    return {
        "views": max(0, views),
        "likes": max(0, likes),
        "comments": max(0, comments),
        "shares": max(0, shares),
    }


def build_default_fetcher(timeout: float) -> Fetcher:
    """The real fetcher: live HTTPS calls with the given timeout."""

    def fetch(
        platform: str, secret: str, metadata: dict[str, Any], items: list[tuple[str, str]]
    ) -> dict[str, Counts]:
        if platform == "youtube":
            return _youtube_stats(secret, items, timeout)
        if platform == "tiktok":
            return _tiktok_stats(secret, items, timeout)
        if platform == "instagram":
            return _instagram_stats(secret, items, timeout)
        if platform == "facebook":
            return _facebook_stats(secret, items, timeout)
        return {}

    return fetch


def _youtube_stats(secret: str, items: list[tuple[str, str]], timeout: float) -> dict[str, Counts]:
    try:
        creds = json.loads(secret)
    except ValueError as exc:
        raise ValueError("youtube connection secret must be a JSON object") from exc
    for field in ("refresh_token", "client_id", "client_secret"):
        if not creds.get(field):
            raise ValueError(f"youtube connection secret is missing: {field}")
    token_response = httpx.post(
        "https://oauth2.googleapis.com/token",
        data={
            "client_id": creds["client_id"],
            "client_secret": creds["client_secret"],
            "refresh_token": creds["refresh_token"],
            "grant_type": "refresh_token",
        },
        timeout=timeout,
    )
    if token_response.status_code >= 400:
        raise ValueError(f"youtube token refresh failed (HTTP {token_response.status_code})")
    access = str(token_response.json().get("access_token") or "")
    if not access:
        raise ValueError("youtube token refresh returned no access_token")

    out: dict[str, Counts] = {}
    for start in range(0, len(items), _BATCH_IDS):
        chunk = items[start : start + _BATCH_IDS]
        ids = ",".join(external for _, external in chunk)
        response = httpx.get(
            "https://www.googleapis.com/youtube/v3/videos",
            params={"part": "statistics", "id": ids},
            headers={"Authorization": f"Bearer {access}"},
            timeout=timeout,
        )
        if response.status_code >= 400:
            raise ValueError(f"youtube statistics failed (HTTP {response.status_code})")
        by_external = {
            str(row.get("id")): row.get("statistics") or {}
            for row in response.json().get("items", [])
        }
        for video_id, external in chunk:
            stats = by_external.get(external) or {}
            out[video_id] = _counts(
                views=int(stats.get("viewCount") or 0),
                likes=int(stats.get("likeCount") or 0),
                comments=int(stats.get("commentCount") or 0),
            )
    return out


def _tiktok_stats(secret: str, items: list[tuple[str, str]], timeout: float) -> dict[str, Counts]:
    try:
        creds = json.loads(secret)
    except ValueError as exc:
        raise ValueError("tiktok connection secret must be a JSON object") from exc
    for field in ("client_key", "client_secret", "refresh_token"):
        if not creds.get(field):
            raise ValueError(f"tiktok connection secret is missing: {field}")
    access, _ = refresh_access_token(
        creds["client_key"], creds["client_secret"], creds["refresh_token"], timeout=timeout
    )
    out: dict[str, Counts] = {}
    for start in range(0, len(items), _BATCH_IDS):
        chunk = items[start : start + _BATCH_IDS]
        response = httpx.post(
            "https://open.tiktokapis.com/v2/video/query/",
            params={"fields": "id,view_count,like_count,comment_count,share_count"},
            json={"filters": {"publish_ids": [external for _, external in chunk]}},
            headers={"Authorization": f"Bearer {access}"},
            timeout=timeout,
        )
        if response.status_code >= 400:
            raise ValueError(f"tiktok video query failed (HTTP {response.status_code})")
        rows = (response.json().get("data") or {}).get("videos") or []
        by_external = {str(row.get("id")): row for row in rows}
        for video_id, external in chunk:
            row = by_external.get(external) or {}
            out[video_id] = _counts(
                views=int(row.get("view_count") or 0),
                likes=int(row.get("like_count") or 0),
                comments=int(row.get("comment_count") or 0),
                shares=int(row.get("share_count") or 0),
            )
    return out


def _graph_get(url: str, params: dict[str, str], timeout: float) -> httpx.Response:
    return httpx.get(url, params=params, timeout=timeout, follow_redirects=True)


def _instagram_stats(
    secret: str, items: list[tuple[str, str]], timeout: float
) -> dict[str, Counts]:
    out: dict[str, Counts] = {}
    for video_id, media_id in items:
        response = _graph_get(
            f"https://graph.facebook.com/v21.0/{media_id}",
            {"fields": "like_count,comments_count", "access_token": secret},
            timeout,
        )
        if response.status_code >= 400:
            raise ValueError(f"instagram media fetch failed (HTTP {response.status_code})")
        body = response.json()
        out[video_id] = _counts(
            views=0,
            likes=int(body.get("like_count") or 0),
            comments=int(body.get("comments_count") or 0),
        )
    return out


def _facebook_stats(secret: str, items: list[tuple[str, str]], timeout: float) -> dict[str, Counts]:
    out: dict[str, Counts] = {}
    for video_id, external in items:
        response = _graph_get(
            f"https://graph.facebook.com/v21.0/{external}",
            {
                "fields": "likes.limit(0).summary(true),comments.limit(0).summary(true)",
                "access_token": secret,
            },
            timeout,
        )
        if response.status_code >= 400:
            raise ValueError(f"facebook video fetch failed (HTTP {response.status_code})")
        body = response.json()
        out[video_id] = _counts(
            views=0,
            likes=int((body.get("likes") or {}).get("summary", {}).get("total_count") or 0),
            comments=int((body.get("comments") or {}).get("summary", {}).get("total_count") or 0),
        )
    return out


def metrics_cycle(
    settings: Settings, db: SupabaseRest, *, fetcher: Fetcher | None = None
) -> dict[str, int]:
    """Refresh metrics for recent uploads; returns counts {found, updated, failed, skipped}."""
    connections = ConnectionRepository(db, settings.build_cipher())
    logs = ActivityLog(db)
    fetch = fetcher or build_default_fetcher(settings.request_timeout_seconds)
    horizon = (
        datetime.now(UTC) - timedelta(days=settings.metrics_max_age_days)
    ).isoformat()
    rows = db.select(
        "video_platform_status",
        columns=_SELECT_COLUMNS,
        filters={"status": eq("uploaded"), "uploaded_at": f"gte.{horizon}"},
        order="uploaded_at.desc",
        limit=settings.metrics_batch,
    )

    groups: dict[tuple[str, str, str], list[tuple[str, str, str]]] = {}
    for row in rows:
        external = str(row.get("external_id") or "")
        if not external:
            continue
        video = row.get("videos") or {}
        account_id = str(video.get("account_id") or "")
        key = (str(row["user_id"]), str(row["platform"]), account_id)
        groups.setdefault(key, []).append((str(row["video_id"]), external, row["platform"]))

    counts = {"found": len(rows), "updated": 0, "failed": 0, "skipped": 0}
    for (user_id, platform_name, account_id), items in groups.items():
        connection = connections.first_secret(
            UUID(user_id),
            platform_name,  # type: ignore[arg-type]
            account_id=UUID(account_id) if account_id else None,
        )
        if connection is None:
            counts["skipped"] += len(items)
            continue
        try:
            stats = fetch(platform_name, connection.reveal(), connection.metadata or {}, [
                (video_id, external) for video_id, external, _ in items
            ])
        except Exception as exc:  # noqa: BLE001 - one platform must not stop the cycle
            log.warning("metrics fetch failed for %s/%s: %s", user_id[:8], platform_name, exc)
            counts["failed"] += len(items)
            continue
        rows_to_upsert = []
        for video_id, _external, platform_value in items:
            metric = stats.get(video_id)
            if metric is None:
                counts["skipped"] += 1
                continue
            rows_to_upsert.append(
                {
                    "video_id": video_id,
                    "platform": platform_value,
                    "user_id": user_id,
                    **metric,
                    "fetched_at": datetime.now(UTC).isoformat(),
                }
            )
        if rows_to_upsert:
            try:
                db.insert(
                    "video_metrics",
                    cast("list[Mapping[str, Any]]", rows_to_upsert),
                    upsert_on="video_id,platform",
                )
                counts["updated"] += len(rows_to_upsert)
            except Exception as exc:  # noqa: BLE001
                logs.write(
                    UUID(user_id), "warn", "system",
                    f"could not store video metrics: {exc}",
                )
                counts["failed"] += len(rows_to_upsert)
    return counts
