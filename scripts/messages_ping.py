#!/usr/bin/env python3
"""Single minimal Anthropic Messages API call (no secrets printed)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import httpx
from ai.config import load_ai_config
from config.env import load_dotenv

load_dotenv(ROOT / ".env")


def main() -> int:
    config = load_ai_config()
    if not config.enabled:
        print("API key not loaded", file=sys.stderr)
        return 1
    payload = {
        "model": config.model,
        "max_tokens": 16,
        "system": 'Reply with JSON only: {"ok":true}',
        "messages": [{"role": "user", "content": "ping"}],
    }
    headers = {
        "x-api-key": config.api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    with httpx.Client(timeout=config.timeout_sec) as http:
        response = http.post(
            "https://api.anthropic.com/v1/messages",
            headers=headers,
            json=payload,
        )
    print(f"HTTP {response.status_code}")
    if response.status_code >= 400:
        body = response.text
        if config.api_key and config.api_key in body:
            body = body.replace(config.api_key, "[REDACTED]")
        print(f"Error body: {body[:500]}")
        return 1
    data = response.json()
    text = ""
    for block in data.get("content", []):
        if block.get("type") == "text":
            text += block.get("text", "")
    print(f"OK model={config.model} preview={text[:60]!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())