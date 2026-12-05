"""Tests for the PostgREST client: request shapes, retries and error mapping."""

from __future__ import annotations

import httpx
import pytest

from reelflow_worker.supabase_rest import SupabaseRest, eq, is_null
from reelflow_worker.errors import SupabaseError

BASE = "https://abcdxyz.supabase.co"
KEY = "service-role-key-" + "x" * 24


def make(handler: object, *, sleeps: list[float] | None = None) -> SupabaseRest:
    return SupabaseRest(
        BASE,
        KEY,
        transport=httpx.MockTransport(handler),  # type: ignore[arg-type]
        sleep=(lambda s: sleeps.append(s)) if sleeps is not None else (lambda s: None),  # type: ignore[arg-type,return-value]
    )


def test_select_sends_filters_order_and_limit() -> None:
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["params"] = dict(request.url.params)
        return httpx.Response(200, json=[{"id": 1}])

    db = make(handler)
    rows = db.select(
        "videos",
        columns="id,queue_rank",
        filters={"account_id": eq("abc"), "status": is_null()},
        order="queue_rank.asc",
        limit=5,
    )
    assert rows == [{"id": 1}]
    assert seen["params"]["select"] == "id,queue_rank"
    assert seen["params"]["account_id"] == "eq.abc"
    assert seen["params"]["status"] == "is.null"
    assert seen["params"]["order"] == "queue_rank.asc"
    assert seen["params"]["limit"] == "5"


def test_insert_posts_rows_with_representation() -> None:
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = request.read()
        seen["prefer"] = request.headers.get("Prefer")
        return httpx.Response(201, json=[{"id": 1}])

    rows = make(handler).insert("activity_logs", {"user_id": "u1"})
    assert rows == [{"id": 1}]
    assert seen["body"] == b'{"user_id": "u1"}'
    assert seen["prefer"] == "return=representation"


def test_insert_upsert_sets_on_conflict() -> None:
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["prefer"] = request.headers.get("Prefer")
        seen["params"] = dict(request.url.params)
        return httpx.Response(200, json=[])

    make(handler).insert("videos", {"x": 1}, upsert_on="account_id,video_url")
    assert seen["params"]["on_conflict"] == "account_id,video_url"
    assert "resolution=merge-duplicates" in seen["prefer"]


def test_update_refuses_missing_filters() -> None:
    with pytest.raises(ValueError):
        make(lambda r: httpx.Response(200, json=[])).update("videos", {"x": 1}, filters={})


def test_update_patches_with_filters() -> None:
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["method"] = request.method
        seen["params"] = dict(request.url.params)
        return httpx.Response(200, json=[{"id": 1}])

    rows = make(handler).update("connections", {"status": "error"}, filters={"id": eq("c1")})
    assert rows == [{"id": 1}]
    assert seen["method"] == "PATCH"
    assert seen["params"]["id"] == "eq.c1"


def test_rpc_posts_json_to_rpc_path() -> None:
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["body"] = request.read()
        return httpx.Response(200, json=[{"video_id": "v", "inserted": True, "queue_rank": 1}])

    rows = make(handler).rpc("enqueue_video", {"p_video_url": "https://x"})
    assert rows == [{"video_id": "v", "inserted": True, "queue_rank": 1}]
    assert seen["path"].endswith("/rpc/enqueue_video")
    assert seen["body"] == b'{"p_video_url": "https://x"}'


def test_get_retries_on_503_then_succeeds() -> None:
    sleeps: list[float] = []
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(503 if calls["n"] == 1 else 200, json=[{"ok": True}])

    rows = make(handler, sleeps=sleeps).select("app_meta")
    assert rows == [{"ok": True}]
    assert calls["n"] == 2
    assert sleeps == [0.5]


def test_get_gives_up_after_max_retries_on_429() -> None:
    sleeps: list[float] = []
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(429, json={"message": "Too many requests"})

    with pytest.raises(SupabaseError) as exc:
        make(handler, sleeps=sleeps).select("app_meta")
    assert calls["n"] == 4  # initial + 3 retries
    assert len(sleeps) == 3
    assert exc.value.status == 429
    assert "Too many requests" in str(exc.value)


def test_post_is_never_retried_on_server_error() -> None:
    sleeps: list[float] = []
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(500, json={"message": "boom"})

    with pytest.raises(SupabaseError):
        make(handler, sleeps=sleeps).rpc("enqueue_video", {})
    assert calls["n"] == 1  # a re-sent claim could duplicate work
    assert sleeps == []


def test_get_retries_on_connect_error() -> None:
    sleeps: list[float] = []
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx.ConnectError("down", request=request)
        return httpx.Response(200, json=[])

    assert make(handler, sleeps=sleeps).select("app_meta") == []
    assert calls["n"] == 2


def test_post_retries_when_request_was_never_sent() -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx.ConnectTimeout("timeout", request=request)
        return httpx.Response(200, json={"ok": 1})

    assert make(handler).rpc("mark_upload_result", {}) == {"ok": 1}
    assert calls["n"] == 2


def test_post_does_not_retry_after_request_was_sent() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout", request=request)

    with pytest.raises(SupabaseError, match="cannot reach Supabase"):
        make(handler).rpc("enqueue_video", {})


def test_error_body_fields_are_mapped() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            409,
            json={
                "message": "duplicate key value",
                "code": "23505",
                "details": "Key (video_url) already exists",
                "hint": None,
            },
        )

    with pytest.raises(SupabaseError) as exc:
        make(handler).select("videos")
    assert exc.value.code == "23505"
    assert exc.value.status == 409
    assert exc.value.details and "already exists" in exc.value.details
    assert "[23505]" in str(exc.value) and "(HTTP 409)" in str(exc.value)


def test_non_json_error_body_falls_back_to_status_message() -> None:
    with pytest.raises(SupabaseError, match="HTTP 500"):
        make(lambda r: httpx.Response(500, text="<html>oops</html>")).select("videos")


def test_non_json_success_body_is_an_error() -> None:
    with pytest.raises(SupabaseError, match="non-JSON"):
        make(lambda r: httpx.Response(200, text="<html>oops</html>")).select("videos")


def test_empty_success_body_returns_none() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(204)

    assert make(handler).rpc("reset_stale_uploads", {}) is None


def test_repr_never_exposes_the_key() -> None:
    assert KEY not in repr(make(lambda r: httpx.Response(200, json=[])))


def test_module_level_helpers() -> None:
    assert eq("x") == "eq.x"
    assert is_null() == "is.null"
