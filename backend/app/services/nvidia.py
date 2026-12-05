"""Minimal NVIDIA Build (OpenAI-compatible) chat client.

Server side only: the API key never reaches the browser. Every call has a
short timeout and returns plain text; callers validate and fall back.
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class NvidiaUnavailable(Exception):
    """Not configured, timed out, rate-limited or returned an error."""


@dataclass
class ChatResult:
    text: str
    model: str
    latency_ms: int


def chat(messages: list[dict[str, Any]], *, model: str, max_tokens: int = 600, temperature: float = 0.2) -> ChatResult:
    settings = get_settings()
    key = settings.NVIDIA_API_KEY.get_secret_value()
    if not key or not model:
        raise NvidiaUnavailable("not_configured")
    started = time.perf_counter()
    try:
        res = httpx.post(
            f"{settings.NVIDIA_BASE_URL.rstrip('/')}/chat/completions",
            json={"model": model, "messages": messages, "max_tokens": max_tokens, "temperature": temperature},
            headers={"Authorization": f"Bearer {key}", "Accept": "application/json"},
            timeout=httpx.Timeout(settings.NVIDIA_TIMEOUT_SECONDS, connect=5.0),
        )
    except httpx.HTTPError as exc:
        logger.warning("NVIDIA request failed", extra={"error": type(exc).__name__})
        raise NvidiaUnavailable("network") from exc
    latency = int((time.perf_counter() - started) * 1000)
    if res.status_code != 200:
        logger.warning("NVIDIA returned an error", extra={"status": res.status_code, "body": res.text[:200]})
        raise NvidiaUnavailable(f"http_{res.status_code}")
    try:
        choice = res.json()["choices"][0]
        text = choice["message"].get("content") or ""
    except (ValueError, KeyError, IndexError) as exc:
        raise NvidiaUnavailable("bad_response") from exc
    if not text.strip():
        # e.g. a reasoning model used its whole token budget thinking.
        raise NvidiaUnavailable(f"empty_reply_{choice.get('finish_reason') or 'unknown'}")
    return ChatResult(text=strip_reasoning(text), model=model, latency_ms=latency)


def strip_reasoning(text: str) -> str:
    """Remove <think>…</think> blocks some reasoning models emit."""
    return re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()


def extract_json_object(text: str) -> dict[str, Any] | None:
    import json

    text = re.sub(r"```(?:json)?", "", text)
    match = re.search(r"\{.*\}", text, flags=re.S)
    if not match:
        return None
    try:
        value = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None
