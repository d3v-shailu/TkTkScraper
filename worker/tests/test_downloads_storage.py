"""Tests for yt-dlp download wrapper and Supabase Storage upload."""

from __future__ import annotations

import subprocess
from pathlib import Path

import httpx
import pytest
from reelflow_worker.downloads import download_video, remove_file
from reelflow_worker.errors import DownloadError
from reelflow_worker.storage import StorageError, SupabaseStorage


# ------------------------------------------------------------- downloads ----
def fake_runner(returncode: int = 0, create: bool = True):
    def runner(cmd: list[str], *, timeout: int) -> subprocess.CompletedProcess[bytes]:
        out = cmd[cmd.index("-o") + 1]
        if create:
            Path(out).write_bytes(b"0123456789")
        return subprocess.CompletedProcess(cmd, returncode, b"", b"")

    return runner


def test_download_video_returns_path_and_size(tmp_path: Path) -> None:
    result = download_video(
        "https://tiktok.com/@u/video/1", dest_dir=tmp_path, video_id="abc",
        runner=fake_runner(),
    )
    assert result.size_bytes == 10
    assert Path(result.path).name == "abc.mp4"


def test_download_video_builds_yt_dlp_command(tmp_path: Path) -> None:
    seen = {}

    def runner(cmd: list[str], *, timeout: int) -> subprocess.CompletedProcess[bytes]:
        seen["cmd"] = cmd
        seen["timeout"] = timeout
        return fake_runner()(cmd, timeout=timeout)

    download_video("https://tiktok.com/@u/video/2", dest_dir=tmp_path, video_id="v2", runner=runner)
    cmd = seen["cmd"]
    assert "yt_dlp" in cmd
    assert "--no-playlist" in cmd
    assert "https://tiktok.com/@u/video/2" in cmd


def test_download_video_nonzero_exit_raises(tmp_path: Path) -> None:
    with pytest.raises(DownloadError, match="exit 1"):
        download_video(
            "https://tiktok.com/x", dest_dir=tmp_path, video_id="v",
            runner=fake_runner(returncode=1),
        )


def test_download_video_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(DownloadError, match="no file"):
        download_video(
            "https://tiktok.com/x", dest_dir=tmp_path, video_id="v",
            runner=fake_runner(create=False),
        )


def test_download_video_timeout_raises(tmp_path: Path) -> None:
    def runner(cmd: list[str], *, timeout: int) -> subprocess.CompletedProcess[bytes]:
        raise subprocess.TimeoutExpired(cmd, timeout)

    with pytest.raises(DownloadError, match="timed out"):
        download_video("https://tiktok.com/x", dest_dir=tmp_path, video_id="v", runner=runner)


def test_remove_file_is_best_effort(tmp_path: Path) -> None:
    file = tmp_path / "gone.mp4"
    file.write_bytes(b"x")
    remove_file(file)
    remove_file(file)  # already gone: must not raise
    assert not file.exists()


# --------------------------------------------------------------- storage ----
def make_storage(handler) -> SupabaseStorage:
    return SupabaseStorage(
        "https://abcdxyz.supabase.co", "service-key", bucket="videos",
        transport=httpx.MockTransport(handler),
    )


def test_storage_upload_returns_public_url(tmp_path: Path) -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["type"] = request.headers.get("Content-Type")
        seen["upsert"] = request.headers.get("x-upsert")
        seen["auth"] = request.headers.get("Authorization")
        return httpx.Response(200, json={"Key": "videos/x.mp4"})

    file = tmp_path / "x.mp4"
    file.write_bytes(b"data")
    url = make_storage(handler).upload_file(file, "user-1/x.mp4")
    assert url == "https://abcdxyz.supabase.co/storage/v1/object/public/videos/user-1/x.mp4"
    assert seen["path"] == "/storage/v1/object/videos/user-1/x.mp4"
    assert seen["type"] == "video/mp4"
    assert seen["upsert"] == "true"
    assert seen["auth"] == "Bearer service-key"


def test_storage_upload_rejects_missing_file(tmp_path: Path) -> None:
    with pytest.raises(StorageError, match="missing or empty"):
        make_storage(lambda r: httpx.Response(200)).upload_file(tmp_path / "nope.mp4", "x")


def test_storage_upload_error_includes_message(tmp_path: Path) -> None:
    file = tmp_path / "x.mp4"
    file.write_bytes(b"data")
    storage = make_storage(
        lambda r: httpx.Response(403, json={"message": "new object violates RLS"})
    )
    with pytest.raises(StorageError, match="403.*RLS"):
        storage.upload_file(file, "x")
