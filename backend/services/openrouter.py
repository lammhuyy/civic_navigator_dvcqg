from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any

import httpx

from backend.config import CONFIG


class OpenRouterError(RuntimeError):
    pass


def _headers() -> dict[str, str]:
    if not CONFIG.openrouter_api_key:
        raise OpenRouterError("OPENROUTER_API_KEY is not set")
    return {
        "Authorization": f"Bearer {CONFIG.openrouter_api_key}",
        "HTTP-Referer": "https://civic-navigator.local",
        "X-Title": "Civic Navigator",
        "Content-Type": "application/json",
    }


async def call_llm(messages: list[dict], stream: bool = False) -> str:
    payload = {
        "model": CONFIG.openrouter_model,
        "messages": messages,
        "max_tokens": 2000,
        "temperature": 0.2,
        "stream": stream,
    }
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                f"{CONFIG.openrouter_base_url}/chat/completions",
                headers=_headers(),
                json=payload,
            )
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"]
    except Exception as e:  # noqa: BLE001
        raise OpenRouterError(str(e)) from e


async def stream_llm_tokens(messages: list[dict]) -> AsyncIterator[str]:
    payload: dict[str, Any] = {
        "model": CONFIG.openrouter_model,
        "messages": messages,
        "max_tokens": 2000,
        "temperature": 0.2,
        "stream": True,
    }
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            async with client.stream(
                "POST",
                f"{CONFIG.openrouter_base_url}/chat/completions",
                headers=_headers(),
                json=payload,
            ) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line or not line.startswith("data:"):
                        continue
                    data = line.removeprefix("data:").strip()
                    if data == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data)
                        token = chunk["choices"][0]["delta"].get("content", "")
                        if token:
                            yield token
                    except Exception:
                        continue
    except Exception as e:  # noqa: BLE001
        raise OpenRouterError(str(e)) from e


async def call_vision(screenshot_b64: str, prompt: str) -> dict:
    # Hard constraint P5: do not include conversation history with user-entered data.
    messages = [
        {
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{screenshot_b64}"}},
                {"type": "text", "text": prompt},
            ],
        }
    ]
    result = await call_llm(messages, stream=False)
    clean = (
        result.strip()
        .removeprefix("```json")
        .removeprefix("```")
        .removesuffix("```")
        .strip()
    )
    return json.loads(clean)
