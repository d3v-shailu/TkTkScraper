"""Shared fixtures. Tests never read a real .env from disk and never touch the network."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from reelflow_worker.config import Settings, load_settings

VALID: dict[str, str] = {
    "supabase_url": "https://abcdxyz.supabase.co",
    "supabase_service_role_key": "service-role-key-" + "x" * 24,
    "encryption_key": "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=",
}


@pytest.fixture(autouse=True)
def _clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Isolate tests from shell env vars and any .env file lying around."""
    monkeypatch.setattr(Settings, "model_config", {**Settings.model_config, "env_file": None})
    for name in (
        "SUPABASE_URL",
        "SUPABASE_SERVICE_ROLE_KEY",
        "ENCRYPTION_KEY",
        "ENCRYPTION_KEY_PREVIOUS",
        "LOG_LEVEL",
        "WORKER_ID",
        "HEALTH_HOST",
        "HEALTH_PORT",
        "REQUEST_TIMEOUT_SECONDS",
        "SCHEDULER_ENABLED",
        "DOWNLOAD_DIR",
        "STORAGE_BUCKET",
    ):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def make_settings() -> object:
    def _make(**overrides: object) -> Settings:
        return load_settings(**{**VALID, **overrides})  # type: ignore[arg-type]

    return _make
