"""Tests for the TikTok Content Posting publisher, direct downloads and
rotated refresh-token persistence."""

from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from reelflow_worker.crypto import connection_aad
from reelflow_worker.downloads import download_direct, is_direct_media
from reelflow_worker.errors import DownloadError, PublishError
from reelflow_worker.models import ConnectionSecret, DownloadedVideo
from reelflow_worker.publishers import build_publisher
from reelflow_worker.publishers.tiktok import build_tiktok
from reelflow_worker.repositories.connections import ConnectionRepository

from tests.helpers import FakeDb, encrypt_for

SECRET = json.dumps(
    {"refresh_token": "rt-1", "client_key": "key-1", "client_secret": "sec-1"}
)


def video_file(tmp_path: Path, size: int = 32) -> DownloadedVideo:
    file = tmp_path / "clip.mp4"
    file.write_bytes(b"0" * size)
    return DownloadedVideo(path=str(file), size_bytes=size)


def transport(handler: httpx.MockTransport) -> httpx.MockTransport:
    return handler


def make_publisher(
    *,
    saved_secrets: list[str] | None = None,
    handler=None,
    **kwargs,
):
    saver = (
        (lambda plaintext: saved_secrets.append(plaintext))
        if saved_secrets is not None
        else None
    )
    return build_tiktok(
        SECRET,
        {},
        secret_saver=saver,
        transport=httpx.MockTransport(handler) if handler else None,
        poll_seconds=0.0,
        max_wait_seconds=0.5,
        sleep=lambda _s: None,
        **kwargs,
    )


def handler_ok(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path == "/v2/oauth/token/":
        return httpx.Response(200, json={"access_token": "at-1", "refresh_token": "rt-2"})
    if path == "/v2/post/publish/video/init/":
        return httpx.Response(
            200, json={"error": {"code": "ok"}, "data": {"publish_id": "p-1", "upload_url": "https://upload.example/chunk"}}
        )
    if request.url.host == "upload.example":
        assert request.headers["Content-Range"].startswith("bytes 0-")
        return httpx.Response(200)
    if path == "/v2/post/publish/status/fetch/":
        return httpx.Response(200, json={"data": {"status": "PUBLISHED"}})
    return httpx.Response(500)


def test_publish_happy_path_with_token_rotation(tmp_path) -> None:
    saved: list[str] = []
    publisher = make_publisher(saved_secrets=saved, handler=handler_ok)
    result = publisher.publish(video_file(tmp_path), title="T", description="D")
    assert result.external_id == "p-1"
    # the rotated refresh token was persisted as a full secret payload
    assert len(saved) == 1
    assert json.loads(saved[0])["refresh_token"] == "rt-2"
    assert json.loads(saved[0])["client_key"] == "key-1"


def test_init_error_raises(tmp_path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v2/oauth/token/":
            return httpx.Response(200, json={"access_token": "at-1"})
        return httpx.Response(200, json={"error": {"code": "spam_risk", "message": "blocked"}})

    publisher = make_publisher(handler=handler)
    with pytest.raises(PublishError, match="blocked"):
        publisher.publish(video_file(tmp_path), title="T", description="")


def test_failed_status_raises(tmp_path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/v2/oauth/token/":
            return httpx.Response(200, json={"access_token": "at-1"})
        if path == "/v2/post/publish/video/init/":
            return httpx.Response(200, json={"data": {"publish_id": "p", "upload_url": "https://u/x"}})
        if request.url.host == "u":
            return httpx.Response(200)
        return httpx.Response(200, json={"data": {"status": "FAILED", "fail_reason": "music"}})

    publisher = make_publisher(handler=handler)
    with pytest.raises(PublishError, match="music"):
        publisher.publish(video_file(tmp_path), title="T", description="")


def test_token_refresh_failure_raises(tmp_path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403)

    publisher = make_publisher(handler=handler)
    with pytest.raises(PublishError, match="token refresh"):
        publisher.publish(video_file(tmp_path), title="T", description="")


def test_factory_builds_tiktok_and_requires_secret_fields() -> None:
    connection = ConnectionSecret(
        id=uuid4(), kind="tiktok", label="default", account_id=uuid4(),
        metadata={}, value=__import__("pydantic").SecretStr(SECRET),
    )
    publisher = build_publisher("tiktok", connection)
    assert publisher.platform == "tiktok"
    with pytest.raises(Exception, match="client_key"):
        build_tiktok('{"refresh_token":"r"}', {})


# ------------------------------------------------------------------ uploads --
def test_is_direct_media() -> None:
    assert is_direct_media("https://x.supabase.co/storage/v1/object/public/videos/a/b.mp4")
    assert is_direct_media("https://cdn.example.com/clip.MOV?token=1")
    assert is_direct_media("https://cdn.example.com/clip.webm")
    assert not is_direct_media("https://www.tiktok.com/@user/video/123")


def test_download_direct_writes_file(tmp_path) -> None:
    def get(url, **kw):
        return httpx.Response(200, content=b"12345", headers={"content-length": "5"})

    result = download_direct(
        "https://x.supabase.co/storage/v1/object/public/videos/u/v.mp4",
        dest_dir=tmp_path, video_id="v1", get=get,
    )
    assert Path(result.path).read_bytes() == b"12345"
    assert result.size_bytes == 5


def test_download_direct_rejects_too_large(tmp_path) -> None:
    def get(url, **kw):
        return httpx.Response(200, content=b"x" * 10, headers={"content-length": "10"})

    with pytest.raises(DownloadError, match="too large"):
        download_direct("https://x/v.mp4", dest_dir=tmp_path, video_id="v", max_bytes=5, get=get)


def test_download_direct_rejects_http_error(tmp_path) -> None:
    def get(url, **kw):
        return httpx.Response(404)

    with pytest.raises(DownloadError, match="404"):
        download_direct("https://x/v.mp4", dest_dir=tmp_path, video_id="v", get=get)


# --------------------------------------------------- rotated token persistence
def test_update_secret_round_trips(make_settings) -> None:
    settings = make_settings()
    connection_id = "c0000000-0000-0000-0000-000000000009"
    first = encrypt_for(settings, connection_id, "old-secret")
    updates: list[dict] = []
    db = FakeDb({
        "select:connections": lambda kw: [
            {"id": connection_id, "user_id": "a0000000-0000-0000-0000-00000000000a",
             "account_id": None, "kind": "tiktok", "label": "default", "priority": 0,
             "secret_ciphertext": first, "metadata": {}, "status": "connected"},
        ],
        "update:connections": lambda payload: updates.append(payload["values"]) or [],
    })
    repo = ConnectionRepository(db, settings.build_cipher())
    secret = repo.list_secrets(
        "a0000000-0000-0000-0000-00000000000a", "tiktok"  # type: ignore[arg-type]
    )[0]
    repo.update_secret(secret, "new-secret")

    assert len(updates) == 1
    # reading back through the repo decrypts the rotated secret
    db.routes["select:connections"] = lambda kw: [
        {"id": connection_id, "user_id": "a0000000-0000-0000-0000-00000000000a",
         "account_id": None, "kind": "tiktok", "label": "default", "priority": 0,
         "secret_ciphertext": updates[0]["secret_ciphertext"], "metadata": {},
         "status": "connected"},
    ]
    again = repo.list_secrets(
        "a0000000-0000-0000-0000-00000000000a", "tiktok"  # type: ignore[arg-type]
    )[0]
    assert again.reveal() == "new-secret"
    assert connection_aad(connection_id)  # sanity: aad helper used implicitly
