from __future__ import annotations

import os
from dataclasses import dataclass

# Pinned Haiku snapshot (see Anthropic model docs; alias: claude-haiku-4-5).
DEFAULT_LLM_MODEL = "claude-haiku-4-5-20251001"


@dataclass(frozen=True)
class AIConfig:
    api_key: str | None
    model: str
    timeout_sec: float
    max_output_tokens: int
    fetch_detail_pages: bool
    max_retries: int = 2

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)


def load_ai_config() -> AIConfig:
    from pathlib import Path

    if not os.environ.get("EASYHOUSE_TESTING"):
        from config.env import load_dotenv

        load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    api_key = (
        os.environ.get("EASYHOUSE_ANTHROPIC_API_KEY", "").strip()
        or os.environ.get("ANTHROPIC_API_KEY", "").strip()
        or None
    )
    model = os.environ.get("EASYHOUSE_LLM_MODEL", DEFAULT_LLM_MODEL).strip()
    timeout = float(os.environ.get("EASYHOUSE_LLM_TIMEOUT_SEC", "30"))
    max_tokens = int(os.environ.get("EASYHOUSE_LLM_MAX_OUTPUT_TOKENS", "1024"))
    fetch_details = os.environ.get("EASYHOUSE_AI_FETCH_DETAILS", "true").lower() in (
        "1",
        "true",
        "yes",
    )
    return AIConfig(
        api_key=api_key,
        model=model,
        timeout_sec=timeout,
        max_output_tokens=max_tokens,
        fetch_detail_pages=fetch_details,
    )