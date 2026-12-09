"""Tiny OpenAI-compatible chat client used by GitHub Models, Hugging Face and
OpenAI. No vendor SDK required - one dependency (`httpx`) covers all three.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import httpx

PROMPT_DIR = Path(__file__).resolve().parent / "prompts"


def load_prompt(name: str) -> str:
    return (PROMPT_DIR / f"{name}.md").read_text(encoding="utf-8")


def extract_json(text: str) -> dict[str, Any]:
    """LLMs love wrapping JSON in prose/fences. Pull the object out anyway."""
    if not text:
        raise ValueError("empty model response")
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", cleaned, re.DOTALL)
    if fence:
        cleaned = fence.group(1).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("no JSON object in model response")
    return json.loads(cleaned[start : end + 1])


class LLMError(RuntimeError):
    pass


async def chat_json(
    *,
    base_url: str,
    api_key: str,
    model: str,
    system: str,
    user: str,
    temperature: float = 0.4,
    timeout: float = 75.0,
) -> dict[str, Any]:
    """Call an OpenAI-compatible /chat/completions endpoint, expect JSON back."""
    if not api_key:
        raise LLMError("missing API key for this provider")

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": temperature,
        "stream": False,
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }

    last_error: Exception | None = None
    async with httpx.AsyncClient(timeout=timeout) as client:
        for attempt in range(2):
            try:
                response = await client.post(
                    f"{base_url.rstrip('/')}/chat/completions", json=payload, headers=headers
                )
                if response.status_code >= 400:
                    raise LLMError(
                        f"{model} returned HTTP {response.status_code}: {response.text[:300]}"
                    )
                data = response.json()
                content = data["choices"][0]["message"]["content"]
                return extract_json(content)
            except (httpx.HTTPError, KeyError, IndexError, ValueError, LLMError) as exc:
                last_error = exc
                if attempt == 0:
                    payload["temperature"] = 0.1
                    continue
    raise LLMError(f"LLM call failed for {model}: {last_error}")