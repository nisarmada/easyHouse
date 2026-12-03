from __future__ import annotations

import json

from ai.client import MockLLMClient
from ai.llm_json import call_with_validation
from ai.schemas import ExtractedListing


def test_validation_retry_succeeds_on_second_attempt() -> None:
    good = json.dumps({"rent_eur": 1200, "red_flags": []})
    client = MockLLMClient(responses=["not json", good])
    result, usage = call_with_validation(
        client,
        system="sys",
        user="user",
        model=ExtractedListing,
        max_retries=2,
    )
    assert result is not None
    assert result.rent_eur == 1200
    assert len(client.calls) == 2
    assert usage.output_tokens > 0


def test_malformed_json_fails_after_retries() -> None:
    client = MockLLMClient(responses=["nope", "still bad", "{{"])
    result, _ = call_with_validation(
        client,
        system="sys",
        user="user",
        model=ExtractedListing,
        max_retries=2,
    )
    assert result is None
    assert len(client.calls) == 3


def test_timeout_returns_none() -> None:
    client = MockLLMClient(fail_with_timeout=True)
    result, _ = call_with_validation(
        client,
        system="sys",
        user="user",
        model=ExtractedListing,
        max_retries=0,
    )
    assert result is None