"""Tests for AI description generation and the describe cycle."""

from __future__ import annotations

import httpx
import pytest
from reelflow_worker.ai import AIError, OpenAICompatibleProvider, parse_model_output
from reelflow_worker.scheduler import describe_cycle

from tests.helpers import FakeDb, encrypt_for

USER = "a0000000-0000-0000-0000-00000000000a"
ACCOUNT = "a1000000-0000-0000-0000-000000000001"
CONNECTION = "c0000000-0000-0000-0000-000000000001"

ACCOUNT_ROW = {
    "id": ACCOUNT, "user_id": USER, "name": "Brand", "timezone": "UTC",
    "videos_per_day": 2, "posting_times": [], "enabled_platforms": ["youtube"],
    "queue_mode": "newest_first", "max_attempts": 5, "paused": False,
}
VIDEO_ROW = {
    "id": "00000000-0000-0000-0000-000000000001", "user_id": USER, "account_id": ACCOUNT,
    "tiktok_profile_id": None, "video_url": "https://tiktok.com/v/1",
    "title": "raw caption", "description": "",
}


# ------------------------------------------------------------ parsing -------
def test_parse_model_output_json() -> None:
    meta = parse_model_output('{"title": "Hello", "description": "World #fun"}')
    assert (meta.title, meta.description) == ("Hello", "World #fun")


def test_parse_model_output_json_in_code_fence() -> None:
    text = "```json\n{\"title\": \"T\", \"description\": \"D\"}\n```"
    meta = parse_model_output(text)
    assert (meta.title, meta.description) == ("T", "D")


def test_parse_model_output_json_with_prose_around_it() -> None:
    text = 'Sure! {"title": "T", "description": "D"} hope that helps'
    meta = parse_model_output(text)
    assert (meta.title, meta.description) == ("T", "D")


def test_parse_model_output_plain_text_fallback() -> None:
    meta = parse_model_output("My title line\nsecond line\nthird line")
    assert meta.title == "My title line"
    assert "second line" in meta.description


def test_parse_model_output_empty_is_an_error() -> None:
    with pytest.raises(AIError, match="empty"):
        parse_model_output("   \n  ")


def test_parse_model_output_falls_back_when_json_fields_are_not_strings() -> None:
    meta = parse_model_output('{"title": 1, "description": "x"}')
    assert meta.title  # treated as plain text rather than crashing


# ------------------------------------------------------------ provider ------
def chat_transport(
    capture: dict, status: int = 200, content: str = '{"title":"T","description":"D"}'
):
    def handler(request: httpx.Request) -> httpx.Response:
        capture["auth"] = request.headers.get("Authorization")
        capture["body"] = request.read()
        return httpx.Response(status, json={"choices": [{"message": {"content": content}}]})

    return httpx.MockTransport(handler)


def test_openrouter_request_shape(make_settings) -> None:
    settings = make_settings()
    capture: dict = {}
    provider = OpenAICompatibleProvider(
        "openrouter", settings.openrouter_base_url, "sk-or-key", "openai/gpt-4o-mini",
        transport=chat_transport(capture),
    )
    meta = provider.generate("a caption", theme="fitness")
    assert (meta.title, meta.description) == ("T", "D")
    assert capture["auth"] == "Bearer sk-or-key"
    assert b"openai/gpt-4o-mini" in capture["body"]
    assert b"fitness" in capture["body"]


def test_provider_http_error_surfaces_message(make_settings) -> None:
    settings = make_settings()

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": {"message": "rate limited"}})

    provider = OpenAICompatibleProvider(
        "openrouter", settings.openrouter_base_url, "k", "m", transport=httpx.MockTransport(handler)
    )
    with pytest.raises(AIError, match="429.*rate limited"):
        provider.generate("c", theme=None)


def test_provider_bad_shape_is_an_error(make_settings) -> None:
    settings = make_settings()
    provider = OpenAICompatibleProvider(
        "openrouter", settings.openrouter_base_url, "k", "m",
        transport=chat_transport({}, content="not used"),
    )
    # simulate a malformed body by pointing at a transport that returns junk
    provider._client = httpx.Client(  # noqa: SLF001 - test rewires the transport
        base_url=provider._client.base_url,
        transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"nope": True})),
    )
    with pytest.raises(AIError, match="unexpected response shape"):
        provider.generate("c", theme=None)


# ------------------------------------------------------------ cycle ---------
def make_db(
    make_settings, *, provider: str = "openrouter", token: str | None = "ai-key"
) -> tuple[FakeDb, object]:
    settings = make_settings()
    kind = provider
    cipher_row = encrypt_for(settings, CONNECTION, token) if token else None
    routes = {
        "select:accounts": lambda kw: [dict(ACCOUNT_ROW)],
        "select:videos": lambda kw: [dict(VIDEO_ROW)],
        "select:user_settings": lambda kw: [{
            "user_id": USER, "ai_provider": provider, "ai_primary_model": "my-model",
            "ai_fallback_model": None, "ai_requests_per_minute": 600,
            "apify_actor_id": "a", "scrape_interval_hours": 24,
        }],
        "select:connections": lambda kw: (
            [{
                "id": CONNECTION, "user_id": USER, "account_id": None, "kind": kind,
                "label": "default", "priority": 0, "secret_ciphertext": cipher_row,
                "metadata": {}, "status": "connected",
            }] if cipher_row else []
        ),
        "select:tiktok_profiles": lambda kw: [],
        "update:videos": lambda payload: [],
        "insert:activity_logs": lambda rows: [],
    }
    return FakeDb(routes), settings


def test_describe_cycle_updates_video(make_settings) -> None:
    db, settings = make_db(make_settings)
    calls = []

    class FakeProvider:
        name = "openrouter"

        def generate(self, caption: str, *, theme: str | None):
            calls.append((caption, theme))
            from reelflow_worker.models import GeneratedMeta

            return GeneratedMeta(title="AI title", description="AI description")

    totals = describe_cycle(
        settings, db, provider_factory=lambda *a: FakeProvider(), sleep=lambda s: None
    )
    assert totals == {"accounts": 1, "described": 1, "failed": 0}
    assert calls and calls[0][0] == "raw caption"
    updates = [c for c in db.calls if c[0] == "update" and c[1] == "videos"]
    assert updates[0][2]["values"]["title"] == "AI title"
    assert updates[0][2]["values"]["description"] == "AI description"


def test_describe_cycle_without_key_logs_and_skips(make_settings) -> None:
    db, settings = make_db(make_settings, token=None)
    totals = describe_cycle(settings, db, provider_factory=lambda *a: None, sleep=lambda s: None)
    assert totals["described"] == 0
    warns = [c for c in db.calls if c[0] == "insert" and c[1] == "activity_logs"]
    assert warns and "no openrouter API key" in warns[0][2]["message"]


def test_describe_cycle_counts_provider_failures(make_settings) -> None:
    db, settings = make_db(make_settings)

    class Broken:
        name = "openrouter"

        def generate(self, caption: str, *, theme: str | None):
            raise AIError("quota exhausted")

    totals = describe_cycle(
        settings, db, provider_factory=lambda *a: Broken(), sleep=lambda s: None
    )
    assert totals == {"accounts": 1, "described": 0, "failed": 1}


def test_describe_cycle_uses_nvidia_model_when_chosen(make_settings) -> None:
    db, settings = make_db(make_settings, provider="nvidia")
    seen = {}

    def factory(kind, key, model, _settings):
        seen["kind"], seen["model"] = kind, model
        from reelflow_worker.models import GeneratedMeta

        class P:
            name = "nvidia"

            def generate(self, caption: str, *, theme: str | None):
                return GeneratedMeta(title="t", description="d")

        return P()

    describe_cycle(settings, db, provider_factory=factory, sleep=lambda s: None)
    assert seen["kind"] == "nvidia"
    assert seen["model"] == "my-model"  # per-user override wins over the default
