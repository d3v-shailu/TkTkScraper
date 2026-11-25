"""Small, dependency-light PostgREST client for the Supabase service role.

Retry policy (deliberately conservative):
  * GET           -> retried on transport errors and 429/502/503/504
  * other methods -> retried only when the connection could not be established, i.e. the
                     request was never sent. Re-sending a claim/insert after an ambiguous
                     failure could duplicate work, so we surface the error instead.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Mapping
from typing import Any

import httpx

from .errors import SupabaseError

_RETRY_STATUS = frozenset({429, 502, 503, 504})


def eq(value: object) -> str:
    return f"eq.{value}"


def is_null() -> str:
    return "is.null"


class SupabaseRest:
    def __init__(
        self,
        base_url: str,
        service_key: str,
        *,
        timeout: float = 30.0,
        max_retries: int = 3,
        backoff_seconds: float = 0.5,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._max_retries = max(0, max_retries)
        self._backoff = backoff_seconds
        self._sleep = sleep
        self._client = httpx.Client(
            base_url=f"{base_url.rstrip('/')}/rest/v1",
            timeout=timeout,
            transport=transport,
            headers={
                "apikey": service_key,
                "Authorization": f"Bearer {service_key}",
                "Accept": "application/json",
            },
        )

    def __repr__(self) -> str:  # never expose the key
        return f"SupabaseRest(base_url={self._client.base_url!s})"

    def close(self) -> None:
        self._client.close()

    # ---- public API -------------------------------------------------------------------
    def select(
        self,
        table: str,
        *,
        columns: str = "*",
        filters: Mapping[str, str] | None = None,
        order: str | None = None,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        params: dict[str, str] = {"select": columns, **(filters or {})}
        if order:
            params["order"] = order
        if limit is not None:
            params["limit"] = str(limit)
        data = self._request("GET", f"/{table}", params=params)
        return _as_rows(data)

    def insert(
        self,
        table: str,
        rows: Mapping[str, Any] | list[Mapping[str, Any]],
        *,
        upsert_on: str | None = None,
    ) -> list[dict[str, Any]]:
        prefer = "return=representation"
        params: dict[str, str] = {}
        if upsert_on:
            prefer = "resolution=merge-duplicates," + prefer
            params["on_conflict"] = upsert_on
        data = self._request("POST", f"/{table}", params=params, json_body=rows, prefer=prefer)
        return _as_rows(data)

    def update(
        self, table: str, values: Mapping[str, Any], *, filters: Mapping[str, str]
    ) -> list[dict[str, Any]]:
        if not filters:
            raise ValueError("refusing to UPDATE without filters")
        data = self._request(
            "PATCH",
            f"/{table}",
            params=dict(filters),
            json_body=values,
            prefer="return=representation",
        )
        return _as_rows(data)

    def rpc(self, function: str, params: Mapping[str, Any] | None = None) -> Any:
        return self._request("POST", f"/rpc/{function}", json_body=params or {})

    # ---- internals --------------------------------------------------------------------
    def _request(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, str] | None = None,
        json_body: Any = None,
        prefer: str | None = None,
    ) -> Any:
        headers = {"Prefer": prefer} if prefer else {}
        if json_body is not None:
            headers["Content-Type"] = "application/json"
        content = json.dumps(json_body, default=str).encode() if json_body is not None else None
        idempotent = method == "GET"

        attempt = 0
        while True:
            try:
                response = self._client.request(
                    method, path, params=params, content=content, headers=headers
                )
            except httpx.TransportError as exc:
                never_sent = isinstance(exc, httpx.ConnectError | httpx.ConnectTimeout)
                if attempt < self._max_retries and (idempotent or never_sent):
                    self._sleep(self._backoff * (2**attempt))
                    attempt += 1
                    continue
                raise SupabaseError(f"cannot reach Supabase: {type(exc).__name__}") from exc

            if response.status_code in _RETRY_STATUS and idempotent and attempt < self._max_retries:
                self._sleep(self._backoff * (2**attempt))
                attempt += 1
                continue
            if response.status_code >= 400:
                raise _error_from(response)
            if not response.content:
                return None
            try:
                return response.json()
            except ValueError as exc:
                raise SupabaseError(
                    "Supabase returned a non-JSON response", status=response.status_code
                ) from exc


def _as_rows(data: Any) -> list[dict[str, Any]]:
    if data is None:
        return []
    if isinstance(data, list):
        return [r for r in data if isinstance(r, dict)]
    if isinstance(data, dict):
        return [data]
    raise SupabaseError("unexpected response shape from Supabase")


def _error_from(response: httpx.Response) -> SupabaseError:
    code = details = hint = None
    message = f"Supabase request failed with HTTP {response.status_code}"
    try:
        body = response.json()
        if isinstance(body, dict):
            message = str(body.get("message") or message)
            code = body.get("code")
            details = body.get("details")
            hint = body.get("hint")
    except ValueError:
        pass
    return SupabaseError(
        message,
        status=response.status_code,
        code=str(code) if code else None,
        details=str(details) if details else None,
        hint=str(hint) if hint else None,
    )
