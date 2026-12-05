"""Telegram notifications driven by the notify_* flags in user_settings.

A user receives messages when they have a `telegram` connection (bot token)
with a chat id in its metadata. Every send is best effort: a broken notifier
logs a warning and never breaks the pipeline cycle that reported the event.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from uuid import UUID

import httpx

from .crypto import Cipher
from .models import Account, ConnectionSecret, TikTokProfile, UserSettings
from .repositories.connections import ConnectionRepository
from .repositories.logs import ActivityLog
from .repositories.profiles import get_user_settings
from .supabase_rest import SupabaseRest, eq

log = logging.getLogger(__name__)

TELEGRAM_API = "https://api.telegram.org"
_MAX_MESSAGE = 4000

# (bot_token, chat_id, text, timeout_seconds) -> raises on failure
Sender = Callable[[str, str, str, float], None]


def _default_sender(token: str, chat_id: str, text: str, timeout: float) -> None:
    response = httpx.post(
        f"{TELEGRAM_API}/bot{token}/sendMessage",
        json={"chat_id": chat_id, "text": text},
        timeout=timeout,
    )
    response.raise_for_status()


class Notifier:
    """Sends one message to every Telegram connection of a user."""

    def __init__(
        self,
        db: SupabaseRest,
        cipher: Cipher,
        logs: ActivityLog,
        *,
        sender: Sender | None = None,
        timeout: float = 30.0,
    ) -> None:
        self._connections = ConnectionRepository(db, cipher)
        self._logs = logs
        self._send: Sender = sender or _default_sender
        self._timeout = timeout

    def targets(self, user_id: UUID) -> list[tuple[ConnectionSecret, str]]:
        """Telegram connections of the user paired with their chat id.

        Connections without a chat id are skipped once with a dashboard warning
        so the misconfiguration is visible.
        """
        pairs: list[tuple[ConnectionSecret, str]] = []
        for secret in self._connections.list_secrets(user_id, "telegram"):
            chat_id = str(secret.metadata.get("chat_id") or "").strip()
            if not chat_id:
                self._logs.write(
                    user_id, "warn", "notifier",
                    f"telegram connection '{secret.label}' has no chat id in its metadata "
                    "- notification skipped",
                )
                continue
            pairs.append((secret, chat_id))
        return pairs

    def send(self, user_id: UUID, text: str) -> int:
        """Deliver to every target; returns how many sends succeeded."""
        delivered = 0
        for secret, chat_id in self.targets(user_id):
            try:
                self._send(secret.reveal(), chat_id, text[:_MAX_MESSAGE], self._timeout)
                delivered += 1
            except Exception as exc:  # noqa: BLE001 - notifications never break a cycle
                self._logs.write(
                    user_id, "warn", "notifier", f"telegram send failed: {exc}"
                )
        return delivered


def notify_upload_result(
    notifier: Notifier, user_settings: UserSettings, account: Account, counts: dict[str, int]
) -> None:
    """One message per account upload run, respecting the user's notify flags."""
    if counts.get("failed", 0) and user_settings.notify_on_failure:
        partial = (
            f" ({counts['uploaded']} succeeded)" if counts.get("uploaded") else ""
        )
        notifier.send(
            account.user_id,
            f"⚠️ ReelFlow: {counts['failed']} upload(s) failed for “{account.name}”{partial}. "
            "Open the dashboard logs for the error details.",
        )
    elif counts.get("uploaded", 0) and user_settings.notify_on_success:
        notifier.send(
            account.user_id,
            f"✅ ReelFlow: {counts['uploaded']} video(s) uploaded for “{account.name}”.",
        )


def notify_scrape_failure(
    notifier: Notifier,
    user_settings: UserSettings,
    account: Account,
    profile: TikTokProfile,
    error: str,
) -> None:
    if not user_settings.notify_on_failure:
        return
    notifier.send(
        account.user_id,
        f"⚠️ ReelFlow: scraping @{profile.username} for “{account.name}” failed: {error}",
    )


def send_pass_summary(
    notifier: Notifier, db: SupabaseRest, totals: dict[str, dict[str, int]]
) -> None:
    """End-of-pass digest for users with a Telegram connection.

    Sent only when the pass actually did something, so idle poll intervals
    never spam the chat. Respects the notify_summary flag.
    """
    scrape = totals.get("scrape", {})
    activity = (
        scrape.get("videos_new", 0)
        + totals.get("describe", {}).get("described", 0)
        + totals.get("upload", {}).get("uploaded", 0)
        + totals.get("upload", {}).get("failed", 0)
        + totals.get("connections", {}).get("failed", 0)
    )
    if activity <= 0:
        return
    try:
        rows = db.select("connections", columns="user_id", filters={"kind": eq("telegram")})
    except Exception as exc:  # noqa: BLE001 - the summary must never break the run
        log.warning("pass summary skipped: could not list telegram users: %s", exc)
        return
    seen: set[UUID] = set()
    for row in rows:
        raw = row.get("user_id")
        try:
            user_id = UUID(str(raw))
        except ValueError:
            continue
        if user_id in seen:
            continue
        seen.add(user_id)
        if not get_user_settings(db, user_id).notify_summary:
            continue
        notifier.send(
            user_id,
            "📋 ReelFlow run: {new} new video(s), {described} described, {uploaded} uploaded, "
            "{failed} upload failure(s), {conn} connection(s) failed their check.".format(
                new=scrape.get("videos_new", 0),
                described=totals.get("describe", {}).get("described", 0),
                uploaded=totals.get("upload", {}).get("uploaded", 0),
                failed=totals.get("upload", {}).get("failed", 0),
                conn=totals.get("connections", {}).get("failed", 0),
            ),
        )
