"""The Phase 2 pipeline: scrape -> describe -> upload, plus the APScheduler wiring.

Each cycle is a plain function taking an open SupabaseRest client, so tests run
them against fakes and the app runs them on a fresh client per job execution.
Multi-worker safety comes from the database: claim_next_upload is atomic and the
upload window RPC gates per-account daily caps and minimum gaps.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from typing import Any
from uuid import UUID

from .ai import AIError, DescriptionProvider, OpenAICompatibleProvider
from .apify import ApifyError, ApifyScraper
from .config import Settings
from .downloads import download_video, remove_file
from .errors import DownloadError, PublishError, ReelflowError
from .models import (
    Account,
    ClaimedUpload,
    DownloadedVideo,
    ScrapedItem,
    TikTokProfile,
    UserSettings,
)
from .publishers import PublisherError, build_publisher
from .repositories.connections import ConnectionRepository
from .repositories.logs import ActivityLog
from .repositories.profiles import (
    all_profiles,
    get_user_settings,
    list_accounts,
    mark_profile_scraped,
    profiles_due,
    videos_without_description,
)
from .repositories.queue import QueueRepository
from .repositories.runs import (
    finish_scrape_run,
    finish_upload_run,
    start_scrape_run,
    start_upload_run,
)
from .storage import StorageError, SupabaseStorage
from .supabase_rest import SupabaseRest

log = logging.getLogger(__name__)

Sleep = Callable[[float], None]
_INCREMENTAL_LIMIT = 30

ScraperFactory = Callable[[str, str], Any]
ProviderFactory = Callable[[str, str, str | None, Settings], DescriptionProvider]
Downloader = Callable[[str, str], DownloadedVideo]
PublisherFactory = Callable[[str, Any, SupabaseStorage | None, str], Any]
StorageFactory = Callable[[], SupabaseStorage | None]


# ---------------------------------------------------------------- scraping ---
def scrape_cycle(
    settings: Settings,
    db: SupabaseRest,
    *,
    scraper_factory: ScraperFactory | None = None,
    sleep: Sleep = time.sleep,
) -> dict[str, int]:
    """Scrape every due profile; returns counts {accounts, profiles, videos_new}."""
    connections = ConnectionRepository(db, settings.build_cipher())
    logs = ActivityLog(db)
    queue = QueueRepository(db)
    make_scraper: ScraperFactory = scraper_factory or (
        lambda token, actor_id: ApifyScraper(
            token,
            poll_seconds=settings.apify_poll_seconds,
            max_wait_seconds=settings.apify_max_wait_seconds,
            sleep=sleep,
        )
    )

    totals = {"accounts": 0, "profiles": 0, "videos_new": 0}
    for account in list_accounts(db):
        if account.paused:
            continue
        totals["accounts"] += 1
        user_settings = get_user_settings(db, account.user_id)
        token = connections.first_secret(account.user_id, "apify")
        if token is None:
            logs.write(
                account.user_id, "warn", "scraper",
                "no Apify token connected - profiles of this account are not scraped",
                account_id=account.id,
            )
            continue
        due = [
            p
            for p in profiles_due(
                db, account.user_id, interval_hours=user_settings.scrape_interval_hours
            )
            if p.account_id == account.id
        ]
        for profile in due:
            totals["profiles"] += 1
            totals["videos_new"] += _scrape_profile(
                db, logs, queue, account, profile, user_settings, make_scraper, token
            )
    return totals


def _scrape_profile(
    db: SupabaseRest,
    logs: ActivityLog,
    queue: QueueRepository,
    account: Account,
    profile: TikTokProfile,
    user_settings: UserSettings,
    make_scraper: ScraperFactory,
    token: Any,
) -> int:
    """Returns the number of newly inserted videos."""
    mode = "incremental" if profile.initial_scraped else "initial"
    limit = (
        profile.video_limit if mode == "initial" else min(_INCREMENTAL_LIMIT, profile.video_limit)
    )
    run_id = start_scrape_run(db, account.user_id, profile.id, mode=mode)
    try:
        scraper = make_scraper(token.reveal(), user_settings.apify_actor_id)
        items: list[ScrapedItem] = scraper.scrape_profile(
            profile.username, limit=limit, actor_id=user_settings.apify_actor_id
        )
        new = 0
        for item in items:
            result = queue.enqueue_video(
                user_id=account.user_id,
                account_id=account.id,
                video_url=item.video_url,
                title=item.caption[:300],
                tiktok_profile_id=profile.id,
                tiktok_video_id=item.tiktok_video_id,
            )
            new += 1 if result.inserted else 0
        finish_scrape_run(db, run_id, status="succeeded", videos_found=len(items), videos_new=new)
        mark_profile_scraped(db, profile.id)
        logs.write(
            account.user_id, "info", "scraper",
            f"@{profile.username}: {len(items)} videos found, {new} new",
            account_id=account.id,
            context={"mode": mode, "profile": profile.username},
        )
        return new
    except (ApifyError, ReelflowError) as exc:
        finish_scrape_run(db, run_id, status="failed", error=str(exc))
        logs.write(
            account.user_id, "error", "scraper",
            f"@{profile.username}: scrape failed: {exc}",
            account_id=account.id,
        )
        return 0


# ---------------------------------------------------------------- describe---
def describe_cycle(
    settings: Settings,
    db: SupabaseRest,
    *,
    provider_factory: ProviderFactory | None = None,
    sleep: Sleep = time.sleep,
) -> dict[str, int]:
    """Generate title/description for queued videos that have none yet."""
    connections = ConnectionRepository(db, settings.build_cipher())
    logs = ActivityLog(db)
    make_provider: ProviderFactory = provider_factory or _default_provider_factory

    totals = {"accounts": 0, "described": 0, "failed": 0}
    for account in list_accounts(db):
        if account.paused:
            continue
        totals["accounts"] += 1
        pending = videos_without_description(db, account.id)
        if not pending:
            continue
        user_settings = get_user_settings(db, account.user_id)
        kind = user_settings.ai_provider
        key = connections.first_secret(account.user_id, kind)
        if key is None:
            logs.write(
                account.user_id, "warn", "ai",
                f"no {kind} API key connected - descriptions are not generated",
                account_id=account.id,
            )
            continue
        model = user_settings.ai_primary_model or (
            settings.default_openrouter_model
            if kind == "openrouter"
            else settings.default_nvidia_model
        )
        themes = {p.id: p.theme for p in all_profiles(db, account.user_id)}
        provider = make_provider(kind, key.reveal(), model, settings)
        pace = 60.0 / max(1, user_settings.ai_requests_per_minute)
        for video in pending:
            profile_id = video.get("tiktok_profile_id")
            try:
                meta = provider.generate(
                    str(video.get("title") or video.get("video_url") or ""),
                    theme=themes.get(UUID(str(profile_id))) if profile_id else None,
                )
            except AIError as exc:
                totals["failed"] += 1
                logs.write(
                    account.user_id, "error", "ai",
                    f"description failed for video {video['id']}: {exc}",
                    account_id=account.id,
                )
                continue
            db.update(
                "videos",
                {"title": meta.title[:300], "description": meta.description[:2000]},
                filters={"id": f"eq.{video['id']}"},
            )
            totals["described"] += 1
            sleep(pace)
    return totals


def _default_provider_factory(
    kind: str, api_key: str, model: str | None, settings: Settings
) -> DescriptionProvider:
    if kind == "nvidia":
        return OpenAICompatibleProvider(
            "nvidia", settings.nvidia_base_url, api_key, model or settings.default_nvidia_model
        )
    return OpenAICompatibleProvider(
        "openrouter",
        settings.openrouter_base_url,
        api_key,
        model or settings.default_openrouter_model,
    )


# ---------------------------------------------------------------- uploading --
def upload_cycle(
    settings: Settings,
    db: SupabaseRest,
    *,
    downloader: Downloader | None = None,
    publisher_factory: PublisherFactory | None = None,
    storage_factory: StorageFactory | None = None,
) -> dict[str, int]:
    """Publish due uploads for every account; returns counts."""
    connections = ConnectionRepository(db, settings.build_cipher())
    logs = ActivityLog(db)
    queue = QueueRepository(db)
    make_downloader: Downloader = downloader or (
        lambda url, video_id: download_video(
            url, dest_dir=settings.download_dir, video_id=video_id
        )
    )
    make_publisher: PublisherFactory = publisher_factory or (
        lambda platform, connection, storage, object_name: build_publisher(
            platform, connection, storage=storage, object_name=object_name
        )
    )
    make_storage: StorageFactory = storage_factory or (
        lambda: SupabaseStorage(
            settings.supabase_url,
            settings.supabase_service_role_key.get_secret_value(),
            bucket=settings.storage_bucket,
        )
    )

    totals = {"accounts": 0, "uploaded": 0, "failed": 0, "skipped": 0}
    for account in list_accounts(db):
        if account.paused:
            continue
        totals["accounts"] += 1
        try:
            window = queue.upload_window(account.id)
        except ReelflowError as exc:
            log.warning("upload window check failed for %s: %s", account.name, exc)
            continue
        if not window.can_upload:
            continue
        claimed = queue.claim_next_upload(account.id, account.enabled_platforms)
        if not claimed:
            continue
        run_id = start_upload_run(db, account.user_id, account.id)
        counts = _publish_claimed(
            logs, queue, connections, settings, account, claimed,
            make_downloader, make_publisher, make_storage,
        )
        totals["uploaded"] += counts["uploaded"]
        totals["failed"] += counts["failed"]
        totals["skipped"] += counts["skipped"]
        status = (
            "succeeded"
            if counts["failed"] == 0
            else ("partial" if counts["uploaded"] else "failed")
        )
        finish_upload_run(
            db, run_id, status=status, uploaded=counts["uploaded"],
            failed=counts["failed"], skipped=counts["skipped"],
        )
    return totals


def _publish_claimed(
    logs: ActivityLog,
    queue: QueueRepository,
    connections: ConnectionRepository,
    settings: Settings,
    account: Account,
    claimed: list[ClaimedUpload],
    make_downloader: Downloader,
    make_publisher: PublisherFactory,
    make_storage: StorageFactory,
) -> dict[str, int]:
    counts = {"uploaded": 0, "failed": 0, "skipped": 0}
    by_video: dict[str, list[ClaimedUpload]] = {}
    for item in claimed:
        by_video.setdefault(str(item.video_id), []).append(item)

    for video_id, items in by_video.items():
        first = items[0]
        try:
            downloaded = make_downloader(first.video_url, video_id)
        except DownloadError as exc:
            for item in items:
                queue.mark_result(item.video_id, item.platform, "failed", error=str(exc)[:500])
                counts["failed"] += 1
            logs.write(
                account.user_id, "error", "uploader",
                f"download failed for {first.video_url}: {exc}", account_id=account.id,
            )
            continue

        needs_storage = any(item.platform == "instagram" for item in items)
        storage: SupabaseStorage | None = None
        object_name = f"{account.user_id}/{video_id}.mp4"
        try:
            if needs_storage:
                storage = make_storage()
                if storage is None:
                    for item in items:
                        if item.platform == "instagram":
                            queue.mark_result(
                                item.video_id, item.platform, "failed",
                                error="storage unavailable for public video URL",
                            )
                            counts["failed"] += 1
                    items = [i for i in items if i.platform != "instagram"]
                    if not items:
                        continue
                else:
                    storage.upload_file(downloaded.path, object_name)
            for item in items:
                counts[_publish_one(
                    logs, queue, connections, account, item, downloaded,
                    make_publisher, storage, object_name,
                )] += 1
        finally:
            remove_file(downloaded.path)
    return counts


def _publish_one(
    logs: ActivityLog,
    queue: QueueRepository,
    connections: ConnectionRepository,
    account: Account,
    item: ClaimedUpload,
    downloaded: DownloadedVideo,
    make_publisher: PublisherFactory,
    storage: SupabaseStorage | None,
    object_name: str,
) -> str:
    """Publish one (video, platform); returns 'uploaded' | 'failed' | 'skipped'."""
    connection = connections.first_secret(
        account.user_id,
        item.platform,
        account_id=account.id,
    )
    if connection is None:
        queue.mark_result(
            item.video_id, item.platform, "skipped",
            error=f"no {item.platform} connection for this account",
        )
        logs.write(
            account.user_id, "warn", "uploader",
            f"{item.platform} not connected - upload skipped", account_id=account.id,
        )
        return "skipped"
    try:
        publisher = make_publisher(item.platform, connection, storage, object_name)
        outcome = publisher.publish(
            downloaded, title=item.title or "Video", description=item.description
        )
    except (PublishError, PublisherError, StorageError, ValueError, OSError) as exc:
        queue.mark_result(item.video_id, item.platform, "failed", error=str(exc)[:500])
        logs.write(
            account.user_id, "error", "uploader",
            f"{item.platform} upload failed for video {item.video_id}: {exc}",
            account_id=account.id,
        )
        return "failed"
    queue.mark_result(
        item.video_id, item.platform, "uploaded",
        external_id=outcome.external_id, external_url=outcome.external_url,
    )
    logs.write(
        account.user_id, "info", "uploader",
        f"{item.platform}: uploaded {item.title or item.video_url}",
        account_id=account.id,
        context={"url": outcome.external_url},
    )
    return "uploaded"


def run_all_cycles(settings: Settings, db: SupabaseRest) -> dict[str, dict[str, int]]:
    """One pass of the whole pipeline (used by `run-once` and tests)."""
    return {
        "scrape": scrape_cycle(settings, db),
        "describe": describe_cycle(settings, db),
        "upload": upload_cycle(settings, db),
    }
