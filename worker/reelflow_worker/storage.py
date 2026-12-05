"""Supabase Storage upload (used to host videos for Instagram's public-URL requirement).

Instagram's content publishing API only accepts a public video URL, so the worker
uploads the downloaded mp4 to a public bucket and hands Instagram that URL.
YouTube and Facebook receive the file bytes directly and do not need this.
"""

from __future__ import annotations

import contextlib
from pathlib import Path
from typing import Any

import httpx

from .errors import ReelflowError


class StorageError(ReelflowError):
    """Uploading to Supabase Storage failed."""


_CONTENT_TYPES = {
    ".mp4": "video/mp4",
    ".mov": "video/quicktime",
    ".webm": "video/webm",
}


class SupabaseStorage:
    def __init__(
        self,
        base_url: str,
        service_key: str,
        *,
        bucket: str,
        timeout: float = 300.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._bucket = bucket
        self._base = base_url.rstrip("/")
        self._client = httpx.Client(
            base_url=f"{base_url.rstrip('/')}/storage/v1",
            timeout=timeout,
            transport=transport,
            headers={"Authorization": f"Bearer {service_key}"},
        )

    def close(self) -> None:
        self._client.close()

    def upload_file(self, path: str | Path, object_name: str) -> str:
        """Upload a local file; returns its public URL (the bucket must be public)."""
        file = Path(path)
        if not file.exists() or file.stat().st_size == 0:
            raise StorageError(f"cannot upload missing or empty file {file.name}")
        content_type = _CONTENT_TYPES.get(file.suffix.lower(), "application/octet-stream")
        response = self._client.post(
            f"/object/{self._bucket}/{object_name}",
            content=file.read_bytes(),
            headers={
                "Content-Type": content_type,
                "x-upsert": "true",
            },
        )
        if response.status_code >= 400:
            detail = ""
            with contextlib.suppress(ValueError):
                detail = str(response.json().get("message", ""))
            raise StorageError(
                f"storage upload failed (HTTP {response.status_code}) {detail}".strip()
            )
        return self.public_url(object_name)

    def public_url(self, object_name: str) -> str:
        return f"{self._base}/storage/v1/object/public/{self._bucket}/{object_name}"

    def list_objects(self, *, prefix: str = "", limit: int = 1000) -> list[dict[str, Any]]:
        """List bucket objects ({name, updated_at, ...}) under a prefix."""
        response = self._client.post(
            f"/object/list/{self._bucket}",
            json={
                "prefix": prefix,
                "limit": limit,
                "offset": 0,
                "sortBy": {"column": "name", "order": "asc"},
            },
        )
        if response.status_code >= 400:
            raise StorageError(f"storage list failed (HTTP {response.status_code})")
        rows = response.json()
        return [row for row in rows if isinstance(row, dict) and row.get("name")]

    def remove_objects(self, names: list[str]) -> None:
        """Delete objects; missing names are ignored by the storage API."""
        if not names:
            return
        response = self._client.post(
            f"/object/{self._bucket}", json={"prefixes": names}
        )
        if response.status_code >= 400:
            raise StorageError(f"storage delete failed (HTTP {response.status_code})")
