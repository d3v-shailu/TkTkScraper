"""AI title/description generation.

OpenRouter and NVIDIA both expose an OpenAI-compatible `POST /chat/completions`,
so one client class serves both; they differ only in base URL, key and default
model. The per-user choice lives in `user_settings.ai_provider`; the API key in
`connections` (kind='openrouter' or 'nvidia', account-wide).

The model is asked for strict JSON; parsing is defensive (code fences, stray
prose) and falls back to using the raw text as the description.
"""

from __future__ import annotations

import json
import logging
import re
import time
from collections.abc import Callable
from typing import Any, Protocol

import httpx

from .errors import ReelflowError
from .models import GeneratedMeta

log = logging.getLogger(__name__)

_SYSTEM_PROMPT = (
    "You rewrite TikTok captions for cross-posting to YouTube, Instagram and Facebook. "
    "Reply with ONLY a JSON object of the form "
    '{"title": "...", "description": "..."} . '
    "Rules: title <= 95 characters, no clickbait lies, no hashtags in the title; "
    "description 1-3 short sentences, include 2-4 relevant hashtags at the end, "
    "keep the original language of the caption."
)

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


class AIError(ReelflowError):
    """The AI provider failed or returned unusable output."""


class DescriptionProvider(Protocol):
    name: str

    def generate(self, caption: str, *, theme: str | None) -> GeneratedMeta: ...


def _extract_json(text: str) -> dict[str, Any] | None:
    cleaned = _FENCE.sub("", text.strip()).strip()
    try:
        parsed = json.loads(cleaned)
    except ValueError:
        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if not match:
            return None
        try:
            parsed = json.loads(match.group(0))
        except ValueError:
            return None
    if not isinstance(parsed, dict):
        return None
    title = parsed.get("title")
    description = parsed.get("description")
    if not isinstance(title, str) or not isinstance(description, str):
        return None
    return {"title": title.strip(), "description": description.strip()}


def parse_model_output(text: str) -> GeneratedMeta:
    """Turn the model's reply into title/description, with a plain-text fallback."""
    parsed = _extract_json(text)
    if parsed and parsed["title"] and parsed["description"]:
        return GeneratedMeta(title=parsed["title"], description=parsed["description"])
    # Fallback: first line becomes the title, the rest the description.
    lines = [line.strip() for line in text.strip().splitlines() if line.strip()]
    if not lines:
        raise AIError("model returned an empty response")
    title = lines[0][:95]
    description = " ".join(lines[1:]) if len(lines) > 1 else lines[0]
    return GeneratedMeta(title=title, description=description[:2000])


class OpenAICompatibleProvider:
    """Works with OpenRouter (https://openrouter.ai/api/v1) and NVIDIA
    (https://integrate.api.nvidia.com/v1) alike."""

    def __init__(
        self,
        name: str,
        base_url: str,
        api_key: str,
        model: str,
        *,
        timeout: float = 60.0,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.name = name
        self._model = model
        self._sleep = sleep
        self._client = httpx.Client(
            base_url=base_url.rstrip("/"),
            timeout=timeout,
            transport=transport,
            headers={"Authorization": f"Bearer {api_key}"},
        )

    def close(self) -> None:
        self._client.close()

    def generate(self, caption: str, *, theme: str | None) -> GeneratedMeta:
        user_prompt = "Caption from TikTok:\n"
        user_prompt += f"{caption.strip()[:2000]}\n"
        if theme:
            user_prompt += f"\nAccount theme: {theme.strip()}\n"
        payload = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            "max_tokens": 400,
            "temperature": 0.7,
        }
        try:
            response = self._client.post("/chat/completions", json=payload)
        except httpx.TransportError as exc:
            raise AIError(f"{self.name}: cannot reach the API: {type(exc).__name__}") from exc
        if response.status_code >= 400:
            detail = ""
            try:
                body = response.json()
                detail = str(body.get("error", {}).get("message") or body.get("detail") or "")
            except ValueError:
                pass
            raise AIError(f"{self.name}: HTTP {response.status_code} {detail}".strip())
        try:
            content = response.json()["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise AIError(f"{self.name}: unexpected response shape") from exc
        if not isinstance(content, str):
            raise AIError(f"{self.name}: model content was not text")
        return parse_model_output(content)
