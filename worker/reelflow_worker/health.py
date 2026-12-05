"""Periodic validation of stored connections so dead tokens surface early.

Every cycle checks the connections whose last check is older than
`connections_check_hours`:

* youtube     - refresh grant against the Google token endpoint (tokens are
                discarded; the publishers mint their own access tokens).
* facebook    - GET the stored page id on the Graph API.
* instagram   - GET the stored IG business account id on the Graph API.
* apify       - GET /v2/users/me with the stored token.
* openrouter  - GET /api/v1/key with the stored key.
* nvidia, telegram - no cheap online check; only `last_checked_at` is refreshed
  (telegram is validated naturally when a notification is sent).

A rejected credential is marked `error` (the upload cycle skips it), while a
transport failure only records a warning message and keeps the connection
usable - a network blip must not pause publishing.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import httpx

from .config import Settings
from .errors import CryptoError
from .repositories.connections import ConnectionRepository
from .repositories.logs import ActivityLog
from .supabase_rest import SupabaseRest

log = logging.getLogger(__name__)

GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
APIFY_ME_URL = "https://api.apify.com/v2/users/me"
OPENROUTER_KEY_URL = "https://openrouter.ai/api/v1/key"


@dataclass(frozen=True)
class CheckResult:
    """Outcome of one credential check. `transient` failures keep the connection."""

    ok: bool
    message: str | None = None
    transient: bool = False


# (kind, decrypted secret, metadata) -> CheckResult, or None when not checkable
Checker = Callable[[str, str, Mapping[str, Any]], CheckResult | None]


def _graph_error(response: httpx.Response) -> str:
    try:
        error = response.json().get("error", {})
        return str(error.get("message") or f"HTTP {response.status_code}")
    except ValueError:
        return f"HTTP {response.status_code}"


def build_default_checker(timeout: float) -> Checker:
    """The real checker: live HTTPS calls with the given timeout."""

    def get_json(
        url: str, *, token: str | None = None, params: Mapping[str, str] | None = None
    ) -> httpx.Response:
        headers = {"Authorization": f"Bearer {token}"} if token else None
        return httpx.get(url, params=params, headers=headers, timeout=timeout)

    def check(kind: str, secret: str, metadata: Mapping[str, Any]) -> CheckResult | None:
        if kind == "youtube":
            return _check_youtube(secret, post=httpx.post, timeout=timeout)
        if kind == "facebook":
            page_id = str(metadata.get("page_id") or "").strip()
            if not page_id:
                return CheckResult(False, "no page id stored in the connection metadata")
            try:
                response = get_json(
                    f"https://graph.facebook.com/v21.0/{page_id}",
                    token=secret,
                    params={"fields": "id"},
                )
            except httpx.HTTPError as exc:
                return CheckResult(False, f"Graph API unreachable: {exc}", transient=True)
            if response.status_code != 200:
                return CheckResult(False, f"page token rejected: {_graph_error(response)}")
            return CheckResult(True)
        if kind == "instagram":
            ig_user_id = str(metadata.get("ig_user_id") or "").strip()
            if not ig_user_id:
                return CheckResult(False, "no Instagram user id stored in the connection metadata")
            try:
                response = get_json(
                    f"https://graph.facebook.com/v21.0/{ig_user_id}",
                    token=secret,
                    params={"fields": "id"},
                )
            except httpx.HTTPError as exc:
                return CheckResult(False, f"Graph API unreachable: {exc}", transient=True)
            if response.status_code != 200:
                return CheckResult(False, f"token rejected: {_graph_error(response)}")
            return CheckResult(True)
        if kind == "apify":
            try:
                response = get_json(APIFY_ME_URL, params={"token": secret})
            except httpx.HTTPError as exc:
                return CheckResult(False, f"Apify API unreachable: {exc}", transient=True)
            if response.status_code != 200:
                return CheckResult(False, f"Apify token rejected (HTTP {response.status_code})")
            return CheckResult(True)
        if kind == "openrouter":
            try:
                response = get_json(OPENROUTER_KEY_URL, token=secret)
            except httpx.HTTPError as exc:
                return CheckResult(False, f"OpenRouter unreachable: {exc}", transient=True)
            if response.status_code != 200:
                return CheckResult(False, f"OpenRouter key rejected (HTTP {response.status_code})")
            return CheckResult(True)
        return None  # nvidia, telegram: no cheap online check

    return check


def _check_youtube(
    secret: str, *, post: Callable[..., httpx.Response], timeout: float
) -> CheckResult:
    try:
        payload = json.loads(secret)
    except ValueError:
        return CheckResult(False, "stored credential is not valid JSON")
    if not isinstance(payload, dict):
        return CheckResult(False, "stored credential is not a JSON object")
    missing = [
        name for name in ("refresh_token", "client_id", "client_secret") if not payload.get(name)
    ]
    if missing:
        return CheckResult(False, f"stored credential is missing: {', '.join(missing)}")
    try:
        response = post(
            GOOGLE_TOKEN_URL,
            data={
                "client_id": payload["client_id"],
                "client_secret": payload["client_secret"],
                "refresh_token": payload["refresh_token"],
                "grant_type": "refresh_token",
            },
            timeout=timeout,
        )
    except httpx.HTTPError as exc:
        return CheckResult(False, f"Google token endpoint unreachable: {exc}", transient=True)
    if response.status_code != 200:
        return CheckResult(False, f"refresh token rejected (HTTP {response.status_code})")
    return CheckResult(True)


def connections_cycle(
    settings: Settings, db: SupabaseRest, *, checker: Checker | None = None
) -> dict[str, int]:
    """Check stale connections; returns counts {checked, healthy, failed, skipped}."""
    repository = ConnectionRepository(db, settings.build_cipher())
    logs = ActivityLog(db)
    check: Checker = checker or build_default_checker(settings.request_timeout_seconds)
    cutoff = (
        datetime.now(UTC) - timedelta(hours=settings.connections_check_hours)
    ).isoformat()

    counts = {"checked": 0, "healthy": 0, "failed": 0, "skipped": 0}
    for row in repository.stale_for_check(cutoff):
        connection_id = UUID(row["id"])
        user_id = UUID(row["user_id"])
        kind = str(row["kind"])
        label = str(row.get("label") or "default")
        was_connected = row.get("status") == "connected"
        try:
            secret = repository.decrypt(row["secret_ciphertext"], connection_id)
        except CryptoError as exc:
            repository.mark_status(
                connection_id, "error", f"cannot decrypt stored credential: {exc}"
            )
            counts["failed"] += 1
            continue
        try:
            result = check(kind, secret, row.get("metadata") or {})
        except Exception as exc:  # noqa: BLE001 - a broken checker must not stop the cycle
            log.exception("connection %s (%s) check crashed", connection_id, kind)
            result = CheckResult(False, f"health check crashed: {exc}", transient=True)

        if result is None:
            repository.touch(connection_id)
            counts["skipped"] += 1
            continue
        counts["checked"] += 1
        if result.ok:
            repository.mark_status(connection_id, "connected", None)
            counts["healthy"] += 1
        elif result.transient:
            # Keep the credential usable; only record why the check could not run.
            repository.mark_status(connection_id, row.get("status") or "connected", result.message)
            counts["skipped"] += 1
        else:
            repository.mark_status(connection_id, "error", result.message)
            counts["failed"] += 1
            if was_connected:
                logs.write(
                    user_id, "warn", "system",
                    f"{kind} connection '{label}' failed its health check: {result.message}",
                    account_id=UUID(row["account_id"]) if row.get("account_id") else None,
                )
    return counts
