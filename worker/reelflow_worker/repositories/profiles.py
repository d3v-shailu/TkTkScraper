"""Reading accounts, TikTok profiles and per-user settings; marking scrape progress."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any, Literal, cast
from uuid import UUID

from ..models import Account, Platform, TikTokProfile, UserSettings
from ..supabase_rest import SupabaseRest, eq

_ACCOUNT_COLUMNS = (
    "id,user_id,name,timezone,videos_per_day,posting_times,enabled_platforms,"
    "queue_mode,max_attempts,paused"
)
_PROFILE_COLUMNS = (
    "id,user_id,account_id,username,theme,video_limit,active,initial_scraped,last_scraped_at"
)
_SETTINGS_COLUMNS = (
    "user_id,ai_provider,ai_primary_model,ai_fallback_model,ai_requests_per_minute,"
    "apify_actor_id,scrape_interval_hours,notify_on_success,notify_on_failure,notify_summary"
)


def _as_platforms(value: object) -> list[Platform]:
    if not isinstance(value, list):
        return []
    return cast(
        list[Platform],
        [v for v in value if v in ("youtube", "instagram", "facebook", "tiktok")],
    )


def list_accounts(db: SupabaseRest) -> list[Account]:
    """All accounts; paused ones are included so the dashboard can see them, but
    callers filter on `paused` before doing work."""
    rows = db.select("accounts", columns=_ACCOUNT_COLUMNS, order="created_at.asc")
    accounts: list[Account] = []
    for row in rows:
        accounts.append(
            Account(
                id=UUID(row["id"]),
                user_id=UUID(row["user_id"]),
                name=row["name"],
                timezone=row.get("timezone") or "UTC",
                videos_per_day=int(row.get("videos_per_day") or 1),
                posting_times=[str(t) for t in (row.get("posting_times") or [])],
                enabled_platforms=_as_platforms(row.get("enabled_platforms"))
                or ["youtube", "instagram", "facebook"],
                queue_mode=row.get("queue_mode") or "newest_first",
                max_attempts=int(row.get("max_attempts") or 5),
                paused=bool(row.get("paused")),
            )
        )
    return accounts


def get_user_settings(db: SupabaseRest, user_id: UUID) -> UserSettings:
    """Per-user pipeline settings; row always exists (created by handle_new_user)."""
    rows = db.select("user_settings", columns=_SETTINGS_COLUMNS, filters={"user_id": eq(user_id)})
    if not rows:
        return UserSettings(user_id=user_id)
    row = rows[0]
    provider = row.get("ai_provider") or "openrouter"
    chosen: Literal["openrouter", "nvidia"] = (
        "nvidia" if provider == "nvidia" else "openrouter"
    )
    return UserSettings(
        user_id=user_id,
        ai_provider=chosen,
        ai_primary_model=row.get("ai_primary_model"),
        ai_fallback_model=row.get("ai_fallback_model"),
        ai_requests_per_minute=int(row.get("ai_requests_per_minute") or 20),
        apify_actor_id=row.get("apify_actor_id") or "clockworks~tiktok-scraper",
        scrape_interval_hours=int(row.get("scrape_interval_hours") or 24),
        notify_on_success=row.get("notify_on_success") is not False,
        notify_on_failure=row.get("notify_on_failure") is not False,
        notify_summary=row.get("notify_summary") is not False,
    )


def profiles_due(
    db: SupabaseRest,
    user_id: UUID,
    *,
    interval_hours: int,
    now: datetime | None = None,
) -> list[TikTokProfile]:
    """Active profiles of one user whose scrape is overdue (or never done)."""
    moment = now or datetime.now(UTC)
    horizon = (moment - timedelta(hours=interval_hours)).isoformat()
    rows = db.select(
        "tiktok_profiles",
        columns=_PROFILE_COLUMNS,
        filters={
            "user_id": eq(user_id),
            "active": eq("true"),
            "initial_scraped": eq("false"),
        },
        order="created_at.asc",
    )
    # PostgREST cannot express "(initial_scraped is false) OR (last_scraped_at < x)"
    # in one simple filter, so the never-scraped rows are fetched above and the
    # overdue ones with a second query.
    rows += db.select(
        "tiktok_profiles",
        columns=_PROFILE_COLUMNS,
        filters={
            "user_id": eq(user_id),
            "active": eq("true"),
            "initial_scraped": eq("true"),
            "last_scraped_at": f"lt.{horizon}",
        },
        order="created_at.asc",
    )
    profiles: list[TikTokProfile] = []
    seen: set[str] = set()
    for row in rows:
        if row["id"] in seen:
            continue
        seen.add(row["id"])
        profiles.append(_profile_from(row))
    return profiles


def all_profiles(db: SupabaseRest, user_id: UUID) -> list[TikTokProfile]:
    rows = db.select(
        "tiktok_profiles", columns=_PROFILE_COLUMNS, filters={"user_id": eq(user_id)}
    )
    return [_profile_from(row) for row in rows]


def _profile_from(row: dict[str, Any]) -> TikTokProfile:
    last = row.get("last_scraped_at")
    return TikTokProfile(
        id=UUID(row["id"]),
        user_id=UUID(row["user_id"]),
        account_id=UUID(row["account_id"]),
        username=row["username"],
        theme=row.get("theme"),
        video_limit=int(row.get("video_limit") or 500),
        active=bool(row.get("active", True)),
        initial_scraped=bool(row.get("initial_scraped")),
        last_scraped_at=datetime.fromisoformat(last.replace("Z", "+00:00")) if last else None,
    )


def mark_profile_scraped(
    db: SupabaseRest, profile_id: UUID, *, when: datetime | None = None
) -> None:
    moment = (when or datetime.now(UTC)).isoformat()
    db.update(
        "tiktok_profiles",
        {
            "last_scraped_at": moment,
            "initial_scraped": True,
            "initial_scraped_at": moment,
        },
        filters={"id": eq(profile_id)},
    )


def unmark_profile_scraped(db: SupabaseRest, profile_id: UUID) -> None:
    """After a failed run so the next poll retries promptly."""
    db.update(
        "tiktok_profiles",
        {"last_scraped_at": None},
        filters={"id": eq(profile_id)},
    )


def account_id_of_profile(db: SupabaseRest, profile_id: UUID, user_id: UUID) -> UUID | None:
    rows = db.select(
        "tiktok_profiles",
        columns="account_id",
        filters={"id": eq(profile_id), "user_id": eq(user_id)},
        limit=1,
    )
    if not rows:
        return None
    return UUID(rows[0]["account_id"])


def videos_without_description(
    db: SupabaseRest, account_id: UUID, *, limit: int = 10
) -> list[dict[str, Any]]:
    """Oldest queued videos that still have no AI description."""
    return db.select(
        "videos",
        columns="id,user_id,account_id,tiktok_profile_id,video_url,title,description",
        filters={"account_id": eq(account_id), "description": eq("")},
        order="queue_rank.asc",
        limit=limit,
    )
