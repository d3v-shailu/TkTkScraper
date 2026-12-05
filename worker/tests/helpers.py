"""Test helpers shared across test modules (FakeDb, secret encryption)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from reelflow_worker.config import Settings
from reelflow_worker.crypto import connection_aad


class FakeDb:
    """Scriptable stand-in for SupabaseRest.

    Routes map keys like "select:videos" or "rpc:enqueue_video" to callables
    receiving the payload and returning the canned value. All calls are recorded.
    """

    def __init__(self, routes: dict[str, Callable[..., Any]] | None = None) -> None:
        self.routes = routes or {}
        self.calls: list[tuple[str, str, Any]] = []

    def _respond(self, key: str, payload: Any) -> Any:
        handler = self.routes.get(key)
        if handler is None:
            raise AssertionError(f"unexpected FakeDb call: {key} ({payload!r})")
        return handler(payload)

    def select(self, table: str, **kwargs: Any) -> Any:
        self.calls.append(("select", table, kwargs))
        return self._respond(f"select:{table}", kwargs)

    def insert(self, table: str, rows: Any, **kwargs: Any) -> Any:
        self.calls.append(("insert", table, rows))
        return self._respond(f"insert:{table}", rows)

    def update(self, table: str, values: Any, *, filters: Any) -> Any:
        self.calls.append(("update", table, {"values": values, "filters": filters}))
        return self._respond(f"update:{table}", {"values": values, "filters": filters})

    def rpc(self, function: str, params: Any = None) -> Any:
        self.calls.append(("rpc", function, params))
        return self._respond(f"rpc:{function}", params)


def encrypt_for(settings: Settings, connection_id: str, plaintext: str) -> str:
    """Build a secret_ciphertext exactly like the app would store it."""
    return settings.build_cipher().encrypt(plaintext, connection_aad(connection_id))
