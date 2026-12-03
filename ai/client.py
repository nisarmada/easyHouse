from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Callable, Protocol

import httpx

from ai.config import AIConfig

logger = logging.getLogger("easyhouse.ai")


@dataclass
class LLMResponse:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: float = 0.0


class LLMClient(Protocol):
    def complete(self, *, system: str, user: str) -> LLMResponse: ...


class AnthropicClient:
    def __init__(self, config: AIConfig) -> None:
        if not config.api_key:
            raise ValueError("Anthropic API key is required")
        self._config = config

    def complete(self, *, system: str, user: str) -> LLMResponse:
        started = time.perf_counter()
        payload = {
            "model": self._config.model,
            "max_tokens": self._config.max_output_tokens,
            "temperature": 0,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        }
        api_key = self._config.api_key
        assert api_key is not None
        headers: dict[str, str] = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        try:
            with httpx.Client(timeout=self._config.timeout_sec) as client:
                response = client.post(
                    "https://api.anthropic.com/v1/messages",
                    headers=headers,
                    json=payload,
                )
                response.raise_for_status()
                data = response.json()
        except httpx.HTTPStatusError as exc:
            from ai.http_errors import log_anthropic_http_error

            log_anthropic_http_error(
                status=exc.response.status_code,
                body=exc.response.text,
                model=self._config.model,
            )
            raise
        except httpx.RequestError as exc:
            logger.error(
                "Anthropic API request failed (model=%s): %s",
                self._config.model,
                exc,
            )
            raise
        latency_ms = (time.perf_counter() - started) * 1000
        blocks = data.get("content") or []
        text_parts = [
            block.get("text", "")
            for block in blocks
            if isinstance(block, dict) and block.get("type") == "text"
        ]
        usage = data.get("usage") or {}
        return LLMResponse(
            text="".join(text_parts),
            input_tokens=int(usage.get("input_tokens", 0)),
            output_tokens=int(usage.get("output_tokens", 0)),
            latency_ms=latency_ms,
        )


@dataclass
class MockLLMClient:
    """Test double with queued responses or a fixed handler."""

    responses: list[str] = field(default_factory=list)
    handler: Callable[..., str] | None = None
    calls: list[tuple[str, str]] = field(default_factory=list)
    fail_with_timeout: bool = False

    def complete(self, *, system: str, user: str) -> LLMResponse:
        self.calls.append((system, user))
        if self.fail_with_timeout:
            raise TimeoutError("mock timeout")
        if self.handler is not None:
            text = self.handler(system=system, user=user)
        elif self.responses:
            text = self.responses.pop(0)
        else:
            text = "{}"
        return LLMResponse(text=text, input_tokens=10, output_tokens=20, latency_ms=1.0)


def build_client(config: AIConfig, client: LLMClient | None = None) -> LLMClient | None:
    if client is not None:
        return client
    if not config.enabled:
        return None
    return AnthropicClient(config)