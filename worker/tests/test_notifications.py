"""Tests for the Telegram notifier and the user_settings notify_* flags."""

from __future__ import annotations

from uuid import uuid4

import pytest

from tests.helpers import FakeDb, encrypt_for
from reelflow_worker.models import Account, TikTokProfile, UserSettings
from reelflow_worker.notify import (
    Notifier,
    notify_scrape_failure,
    notify_upload_result,
    send_pass_summary,
)
from reelflow_worker.repositories.logs import ActivityLog

USER = "a0000000-0000-0000-0000-00000000000a"
ACCOUNT = "a1000000-0000-0000-0000-000000000001"
TG_CONN = "c0000000-0000-0000-0000-000000000004"

SENT: list[tuple[str, str, str]] = []


def _sender_ok(token: str, chat_id: str, text: str, timeout: float) -> None:
    SENT.append((token, chat_id, text))


def _sender_boom(token: str, chat_id: str, text: str, timeout: float) -> None:
    raise RuntimeError("telegram down")


def account() -> Account:
    return Account(id=ACCOUNT, user_id=USER, name="Brand")


def settings(**flags: bool) -> UserSettings:
    return UserSettings(user_id=USER, **flags)


def make_notifier(make_settings, sender, *, metadata: dict | None = None) -> Notifier:
    """Notifier over a FakeDb holding one encrypted telegram connection."""
    settings_obj = make_settings()
    ciphertext = encrypt_for(settings_obj, TG_CONN, "bot-token")
    db = FakeDb({
        "select:connections": lambda kw: [
            {
                "id": TG_CONN, "user_id": USER, "account_id": None, "kind": "telegram",
                "label": "default", "priority": 0, "secret_ciphertext": ciphertext,
                "metadata": metadata if metadata is not None else {"chat_id": "12345"},
                "status": "connected",
            }
        ],
        "insert:activity_logs": lambda rows: [],
    })
    return Notifier(db, settings_obj.build_cipher(), ActivityLog(db), sender=sender)


def test_send_delivers_to_chat_id(make_settings) -> None:
    SENT.clear()
    notifier = make_notifier(make_settings, _sender_ok)
    assert notifier.send(USER, "hello") == 1
    assert SENT == [("bot-token", "12345", "hello")]


def test_send_without_chat_id_is_skipped_and_logged(make_settings) -> None:
    SENT.clear()
    notifier = make_notifier(make_settings, _sender_ok, metadata={})
    assert notifier.send(USER, "hello") == 0
    assert SENT == []


def test_send_failure_is_logged_not_raised(make_settings) -> None:
    SENT.clear()
    notifier = make_notifier(make_settings, _sender_boom)
    assert notifier.send(USER, "hello") == 0  # must not raise


def test_upload_success_and_failure_messages(make_settings) -> None:
    SENT.clear()
    notifier = make_notifier(make_settings, _sender_ok)
    acc = account()

    notify_upload_result(notifier, settings(), acc, {"uploaded": 2, "failed": 0})
    assert len(SENT) == 1 and "2 video(s) uploaded" in SENT[0][2] and "Brand" in SENT[0][2]

    SENT.clear()
    notify_upload_result(notifier, settings(), acc, {"uploaded": 1, "failed": 1})
    assert len(SENT) == 1 and "failed" in SENT[0][2] and "1 succeeded" in SENT[0][2]


def test_notify_flags_are_respected(make_settings) -> None:
    SENT.clear()
    notifier = make_notifier(make_settings, _sender_ok)
    acc = account()

    notify_upload_result(
        notifier, settings(notify_on_success=False), acc, {"uploaded": 1, "failed": 0}
    )
    notify_upload_result(
        notifier, settings(notify_on_failure=False), acc, {"uploaded": 0, "failed": 2}
    )
    notify_scrape_failure(
        notifier, settings(notify_on_failure=False), acc,
        TikTokProfile(id=uuid4(), user_id=USER, account_id=ACCOUNT, username="creator"),
        "boom",
    )
    assert SENT == []  # every flag suppressed its message


def test_scrape_failure_notifies_when_enabled(make_settings) -> None:
    SENT.clear()
    notifier = make_notifier(make_settings, _sender_ok)
    notify_scrape_failure(
        notifier, settings(), account(),
        TikTokProfile(id=uuid4(), user_id=USER, account_id=ACCOUNT, username="creator"),
        "actor crashed",
    )
    assert len(SENT) == 1 and "@creator" in SENT[0][2] and "actor crashed" in SENT[0][2]


def test_pass_summary_only_when_activity_and_flag(make_settings) -> None:
    SENT.clear()
    notifier = make_notifier(make_settings, _sender_ok)
    db = notifier._connections._db  # noqa: SLF001 - test access to the scripted fake
    ciphertext = encrypt_for(make_settings(), TG_CONN, "bot-token")
    telegram_row = {
        "id": TG_CONN, "user_id": USER, "account_id": None, "kind": "telegram",
        "label": "default", "priority": 0, "secret_ciphertext": ciphertext,
        "metadata": {"chat_id": "12345"}, "status": "connected",
    }

    def connections_route(kw: dict) -> list[dict]:
        # the summary query selects only user_id; list_secrets selects full rows
        if kw.get("columns") == "user_id":
            return [{"user_id": USER}, {"user_id": USER}]
        return [dict(telegram_row)]

    # No telegram users -> no sends even with activity.
    db.routes["select:connections"] = lambda kw: []
    send_pass_summary(notifier, db, {"scrape": {"videos_new": 3}})
    assert SENT == []

    # Idle pass -> no sends.
    db.routes["select:connections"] = lambda kw: []
    send_pass_summary(notifier, db, {"scrape": {"videos_new": 0}})
    assert SENT == []

    # Active pass -> one summary per user, honouring notify_summary.
    db.routes["select:connections"] = connections_route
    db.routes["select:user_settings"] = lambda kw: [
        {"user_id": USER, "notify_summary": False}
    ]
    send_pass_summary(notifier, db, {"scrape": {"videos_new": 3}})
    assert SENT == []

    db.routes["select:user_settings"] = lambda kw: [{"user_id": USER}]
    send_pass_summary(
        notifier, db,
        {"scrape": {"videos_new": 2}, "describe": {"described": 2},
         "upload": {"uploaded": 1, "failed": 1}, "connections": {"failed": 0}},
    )
    assert len(SENT) == 1 and "2 new video" in SENT[0][2]


def test_pass_summary_survives_db_errors(make_settings) -> None:
    SENT.clear()
    notifier = make_notifier(make_settings, _sender_ok)
    db = notifier._connections._db  # noqa: SLF001

    def boom(kw: object) -> list[dict]:
        raise RuntimeError("db down")

    db.routes["select:connections"] = boom
    send_pass_summary(notifier, db, {"scrape": {"videos_new": 1}})  # must not raise


@pytest.mark.parametrize("kind", ["youtube", "apify"])
def test_targets_ignore_other_kinds(make_settings, kind: str) -> None:
    notifier = make_notifier(make_settings, _sender_ok)
    db = notifier._connections._db  # noqa: SLF001
    db.routes["select:connections"] = lambda kw: (
        [{"id": TG_CONN, "user_id": USER, "account_id": None, "kind": kind,
          "label": "default", "priority": 0, "secret_ciphertext": "v1.x",
          "metadata": {"chat_id": "1"}, "status": "connected"}]
    )
    # list_secrets filters by kind server-side; the repo's defence-in-depth
    # check drops mismatched rows.
    assert notifier.send(USER, "hello") == 0
