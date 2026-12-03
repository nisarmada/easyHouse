from __future__ import annotations

import logging
from unittest.mock import MagicMock, patch

import httpx
import pytest
from ai.client import AnthropicClient
from ai.config import AIConfig


def test_anthropic_404_logs_error(caplog) -> None:
    config = AIConfig(
        api_key="test-key",
        model="claude-invalid-model-xyz",
        timeout_sec=5,
        max_output_tokens=128,
        fetch_detail_pages=False,
    )
    client = AnthropicClient(config)
    response = httpx.Response(
        404,
        text='{"type":"error","error":{"type":"not_found_error","message":"model not found"}}',
        request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"),
    )
    mock_http = MagicMock()
    mock_http.post.return_value = response
    mock_http.__enter__ = lambda self: self
    mock_http.__exit__ = lambda *args: None

    with caplog.at_level(logging.ERROR, logger="easyhouse.ai"):
        with patch("ai.client.httpx.Client", return_value=mock_http):
            try:
                client.complete(system="sys", user="user")
            except httpx.HTTPStatusError:
                pass

    assert any("Anthropic API HTTP error" in r.message for r in caplog.records)
    assert any("claude-invalid-model-xyz" in r.message for r in caplog.records)


def test_anthropic_billing_400_logs_loud_message(caplog) -> None:
    config = AIConfig(
        api_key="test-key",
        model="claude-haiku-4-5-20251001",
        timeout_sec=5,
        max_output_tokens=128,
        fetch_detail_pages=False,
    )
    client = AnthropicClient(config)
    response = httpx.Response(
        400,
        text='{"type":"error","error":{"message":"Your credit balance is too low"}}',
        request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"),
    )
    mock_http = MagicMock()
    mock_http.post.return_value = response
    mock_http.__enter__ = lambda self: self
    mock_http.__exit__ = lambda *args: None

    with caplog.at_level(logging.ERROR, logger="easyhouse.ai"):
        with patch("ai.client.httpx.Client", return_value=mock_http):
            with pytest.raises(httpx.HTTPStatusError):
                client.complete(system="sys", user="user")

    assert any("Anthropic billing: add credits" in r.message for r in caplog.records)