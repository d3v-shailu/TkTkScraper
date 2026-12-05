"""Downloading a TikTok video with yt-dlp (run as a subprocess module).

Kept as a thin, injectable function so tests never touch the network or disk.
The downloaded file is deleted by the upload cycle once every platform is done.
"""

from __future__ import annotations

import logging
import subprocess
from collections.abc import Callable
from pathlib import Path

import httpx

from .errors import DownloadError
from .models import DownloadedVideo

log = logging.getLogger(__name__)

Runner = Callable[..., subprocess.CompletedProcess[bytes]]

_MEDIA_SUFFIXES = (".mp4", ".mov", ".webm")


def is_direct_media(url: str) -> bool:
    """True when the URL is a plain video file (e.g. a Storage upload) that a
    plain HTTP GET can fetch - no yt-dlp needed."""
    path = url.split("?", 1)[0].lower()
    return path.endswith(_MEDIA_SUFFIXES) or "/storage/v1/object/public/" in url


def download_direct(
    video_url: str,
    *,
    dest_dir: str | Path,
    video_id: str,
    timeout: float = 300.0,
    max_bytes: int = 500 * 1024 * 1024,
    get: Callable[..., httpx.Response] = httpx.get,
) -> DownloadedVideo:
    """Plain HTTP download for direct media URLs (self-uploaded Storage videos)."""
    try:
        response = get(video_url, timeout=timeout, follow_redirects=True)
    except httpx.HTTPError as exc:
        raise DownloadError(f"direct download failed: {exc}") from exc
    if response.status_code >= 400:
        raise DownloadError(f"direct download failed (HTTP {response.status_code})")
    declared = int(response.headers.get("content-length") or 0)
    if declared and declared > max_bytes:
        raise DownloadError(f"video too large: {declared} bytes (cap {max_bytes})")
    if len(response.content) == 0:
        raise DownloadError("direct download produced no data")
    if len(response.content) > max_bytes:
        raise DownloadError(f"video too large: {len(response.content)} bytes (cap {max_bytes})")
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    target = dest / f"{video_id}.mp4"
    target.write_bytes(response.content)
    return DownloadedVideo(path=str(target), size_bytes=len(response.content))


def _default_runner(cmd: list[str], *, timeout: int) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(cmd, capture_output=True, timeout=timeout)  # noqa: S603


def download_video(
    video_url: str,
    *,
    dest_dir: str | Path,
    video_id: str,
    timeout_seconds: int = 600,
    runner: Runner = _default_runner,
) -> DownloadedVideo:
    """Download `video_url` to `dest_dir/<video_id>.mp4` and return path + size."""
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    target = dest / f"{video_id}.mp4"
    cmd = [
        "python",
        "-m",
        "yt_dlp",
        "--quiet",
        "--no-warnings",
        "--no-playlist",
        "-f",
        "mp4/best[ext=mp4]/best",
        "--max-filesize",
        "500M",
        "-o",
        str(target),
        video_url,
    ]
    try:
        result = runner(cmd, timeout=timeout_seconds)
    except subprocess.TimeoutExpired as exc:
        raise DownloadError(f"download timed out after {timeout_seconds}s") from exc
    except OSError as exc:
        raise DownloadError(f"could not run yt-dlp: {exc}") from exc
    if result.returncode != 0:
        stderr = result.stderr.decode("utf-8", "replace")[-400:] if result.stderr else ""
        raise DownloadError(f"yt-dlp failed (exit {result.returncode}) {stderr}".strip())
    if not target.exists() or target.stat().st_size == 0:
        raise DownloadError("yt-dlp produced no file")
    return DownloadedVideo(path=str(target), size_bytes=target.stat().st_size)


def remove_file(path: str | Path) -> None:
    """Best-effort cleanup; a leftover file must never crash the pipeline."""
    try:
        Path(path).unlink(missing_ok=True)
    except OSError as exc:  # pragma: no cover - platform specific
        log.warning("could not remove %s: %s", path, exc)
