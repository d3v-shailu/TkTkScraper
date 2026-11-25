"""Downloading a TikTok video with yt-dlp (run as a subprocess module).

Kept as a thin, injectable function so tests never touch the network or disk.
The downloaded file is deleted by the upload cycle once every platform is done.
"""

from __future__ import annotations

import logging
import subprocess
from collections.abc import Callable
from pathlib import Path

from .errors import DownloadError
from .models import DownloadedVideo

log = logging.getLogger(__name__)

Runner = Callable[..., subprocess.CompletedProcess[bytes]]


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
