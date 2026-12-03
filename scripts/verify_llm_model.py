#!/usr/bin/env python3
"""Verify the configured Anthropic model id exists (requires API key)."""

from __future__ import annotations

import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config.env import load_dotenv

load_dotenv(ROOT / ".env")

from ai.config import DEFAULT_LLM_MODEL, load_ai_config


def main() -> int:
    config = load_ai_config()
    if not config.api_key:
        print(f"Default model id: {DEFAULT_LLM_MODEL}")
        print("No API key — cannot verify against Anthropic (exit 0).")
        return 0
    url = f"https://api.anthropic.com/v1/models/{config.model}"
    headers = {
        "x-api-key": config.api_key,
        "anthropic-version": "2023-06-01",
    }
    response = httpx.get(url, headers=headers, timeout=30)
    print(f"GET {url} -> HTTP {response.status_code}")
    print(response.text[:500])
    return 0 if response.is_success else 1


if __name__ == "__main__":
    raise SystemExit(main())