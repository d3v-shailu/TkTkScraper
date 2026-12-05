"""Tests for the three platform publishers and the factory."""

from __future__ import annotations

from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr
from reelflow_worker.errors import PublishError
from reelflow_worker.models import ConnectionSecret, DownloadedVideo
from reelflow_worker.publishers import PublisherError, build_publisher
from reelflow_worker.publishers.base import parse_secret_json
from reelflow_worker.publishers.facebook import FacebookPublisher
from reelflow_worker.publishers.instagram import InstagramPublisher, build_instagram
from reelflow_worker.publishers.youtube import YouTubePublisher

VIDEO = DownloadedVideo(path="video.mp4", size_bytes=1234)


def connection(kind: str, secret: str, metadata: dict) -> ConnectionSecret:
    return ConnectionSecret(
        id=uuid4(), kind=kind, label="default", account_id=None,
        metadata=metadata, value=SecretStr(secret),
    )


# ------------------------------------------------------- secret parsing -----
def test_parse_secret_json_requires_fields() -> None:
    with pytest.raises(ValueError, match="missing: refresh_token"):
        parse_secret_json("{}", platform="youtube", fields=("refresh_token",))
    with pytest.raises(ValueError, match="JSON object"):
        parse_secret_json("plain-token", platform="youtube", fields=("refresh_token",))


# ---------------------------------------------------------------- youtube ---
def youtube_transport(capture: dict):

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.startswith("https://oauth2.googleapis.com/token"):
            capture["refresh"] = request.read().decode()
            return httpx.Response(200, json={"access_token": "at-1", "expires_in": 3600})
        if "uploadType=resumable" in url:
            capture["init_auth"] = request.headers.get("Authorization")
            capture["init_body"] = request.read().decode()
            return httpx.Response(200, headers={"Location": "https://upload.session/1"})
        if url.startswith("https://upload.session/1"):
            capture["put_len"] = request.headers.get("Content-Length")
            return httpx.Response(200, json={"id": "yt-vid-1"})
        raise AssertionError(url)

    return handler


def test_youtube_publish_flow(tmp_path, monkeypatch) -> None:
    file = tmp_path / "video.mp4"
    file.write_bytes(b"0" * 1234)
    video = DownloadedVideo(path=str(file), size_bytes=1234)
    capture: dict = {}
    publisher = YouTubePublisher(
        "r-tok", "cid", "csec", transport=httpx.MockTransport(youtube_transport(capture))
    )
    result = publisher.publish(video, title="My Title", description="Desc")
    assert result.external_id == "yt-vid-1"
    assert result.external_url == "https://youtu.be/yt-vid-1"
    assert "grant_type=refresh_token" in capture["refresh"]
    assert capture["init_auth"] == "Bearer at-1"
    assert "My Title" in capture["init_body"]
    assert capture["put_len"] == "1234"


def test_youtube_token_failure_raises(tmp_path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": "invalid_grant"})

    publisher = YouTubePublisher("bad", "cid", "csec", transport=httpx.MockTransport(handler))
    with pytest.raises(PublishError, match="token refresh failed"):
        publisher.publish(VIDEO, title="t", description="d")


# --------------------------------------------------------------- facebook ---
def test_facebook_publish_uploads_file(tmp_path) -> None:
    file = tmp_path / "video.mp4"
    file.write_bytes(b"0" * 10)
    video = DownloadedVideo(path=str(file), size_bytes=10)
    capture: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        capture["path"] = request.url.path
        capture["auth"] = request.url.params.get("access_token")
        body = request.read()
        assert b"video.mp4" in body
        return httpx.Response(200, json={"id": "fb-1"})

    publisher = FacebookPublisher("fb-token", "page-1", transport=httpx.MockTransport(handler))
    result = publisher.publish(video, title="T", description="D")
    assert result.external_id == "fb-1"
    assert result.external_url == "https://www.facebook.com/fb-1"
    assert capture["path"] == "/v21.0/page-1/videos"
    assert capture["auth"] == "fb-token"


def test_facebook_error_includes_graph_message(tmp_path) -> None:
    file = tmp_path / "video.mp4"
    file.write_bytes(b"0")
    video = DownloadedVideo(path=str(file), size_bytes=1)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"error": {"message": "permission denied"}})

    publisher = FacebookPublisher("t", "p", transport=httpx.MockTransport(handler))
    with pytest.raises(PublishError, match="permission denied"):
        publisher.publish(video, title="t", description="d")


def test_facebook_requires_page_id_in_metadata() -> None:
    with pytest.raises(ValueError, match="page_id"):
        FacebookPublisher.from_connection('{"access_token": "t"}', {})


# -------------------------------------------------------------- instagram ---
def instagram_transport(capture: dict):
    polls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/ig-user/media") and request.method == "POST":
            capture["create"] = request.read().decode()
            return httpx.Response(200, json={"id": "creation-1"})
        if path.endswith("/creation-1"):
            polls["n"] += 1
            status = "IN_PROGRESS" if polls["n"] == 1 else "FINISHED"
            return httpx.Response(200, json={"status_code": status})
        if path.endswith("/ig-user/media_publish"):
            capture["publish"] = request.read().decode()
            return httpx.Response(200, json={"id": "ig-media-1"})
        raise AssertionError(path)

    return handler


def test_instagram_publish_flow(tmp_path) -> None:
    capture: dict = {}
    publisher = InstagramPublisher(
        "ig-token", "ig-user", "https://storage.example/video.mp4",
        transport=httpx.MockTransport(instagram_transport(capture)), sleep=lambda s: None,
    )
    result = publisher.publish(VIDEO, title="T", description="D")
    assert result.external_id == "ig-media-1"
    assert result.external_url == "https://www.instagram.com/reel/ig-media-1/"
    from urllib.parse import parse_qs

    form = parse_qs(capture["create"])
    assert form["media_type"] == ["REELS"]
    assert form["video_url"] == ["https://storage.example/video.mp4"]
    assert form["caption"] == ["T\n\nD"]
    assert "creation-1" in capture["publish"]


def test_instagram_processing_error_raises() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/ig-user/media"):
            return httpx.Response(200, json={"id": "c1"})
        return httpx.Response(200, json={"status_code": "ERROR", "status": "bad video"})

    publisher = InstagramPublisher(
        "t", "ig-user", "https://x/v.mp4", transport=httpx.MockTransport(handler)
    )
    with pytest.raises(PublishError, match="bad video"):
        publisher.publish(VIDEO, title="t", description="d")


def test_instagram_requires_ig_user_id() -> None:
    with pytest.raises(ValueError, match="ig_user_id"):
        build_instagram('{"access_token": "t"}', {}, "https://x/v.mp4")


# ---------------------------------------------------------------- factory ---
def test_build_publisher_routes_by_platform(make_settings) -> None:
    yt = build_publisher(
        "youtube",
        connection("youtube", '{"refresh_token":"r","client_id":"c","client_secret":"s"}', {}),
    )
    assert isinstance(yt, YouTubePublisher)
    fb = build_publisher(
        "facebook", connection("facebook", '{"access_token":"t"}', {"page_id": "p1"})
    )
    assert isinstance(fb, FacebookPublisher)


def test_build_publisher_instagram_needs_storage(make_settings) -> None:
    with pytest.raises(PublisherError, match="Storage"):
        build_publisher(
            "instagram", connection("instagram", '{"access_token":"t"}', {"ig_user_id": "ig"})
        )


def test_build_publisher_unknown_platform(make_settings) -> None:
    with pytest.raises(PublisherError, match="unknown platform"):
        build_publisher("twitter", connection("youtube", "{}", {}))
