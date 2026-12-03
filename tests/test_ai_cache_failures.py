from __future__ import annotations

import json
from pathlib import Path

import pytest
from ai.cache import content_hash, ensure_cache_table, get_cached_extraction
from ai.client import LLMClient, LLMResponse
from ai.criteria import parse_criteria
from ai.extraction import extract_listing


class _FailClient(LLMClient):
    def complete(self, *, system: str, user: str) -> LLMResponse:
        del system, user
        return LLMResponse(text="not json", input_tokens=1, output_tokens=1, latency_ms=1.0)


class _OkClient(LLMClient):
    def complete(self, *, system: str, user: str) -> LLMResponse:
        del system, user
        body = (
            '{"rent_eur":1200,"bedrooms":2,"surface_m2":null,"furnished":null,'
            '"pets_allowed":null,"address":null,"neighbourhood":null,"red_flags":[]}'
        )
        return LLMResponse(text=body, input_tokens=10, output_tokens=10, latency_ms=5.0)


class _CriteriaFailClient(LLMClient):
    def complete(self, *, system: str, user: str) -> LLMResponse:
        del system, user
        return LLMResponse(
            text='{"min_bedrooms": "two"}',
            input_tokens=1,
            output_tokens=1,
            latency_ms=1.0,
        )


def test_failed_extraction_not_cached() -> None:
    from db.db import get_connection, init_db

    conn = get_connection()
    init_db(conn)
    ensure_cache_table(conn)
    conn.execute("DELETE FROM ai_extraction_cache")
    conn.commit()

    text = "Apartment €1200, 2 bedrooms"
    extracted, _ = extract_listing(
        conn,
        source="eval",
        external_id="fail-cache",
        listing_text=text,
        client=_FailClient(),
    )
    assert extracted is None
    h = content_hash(text)
    assert get_cached_extraction(conn, source="eval", external_id="fail-cache", text_hash=h) is None


def test_successful_extraction_is_cached() -> None:
    from db.db import get_connection, init_db

    conn = get_connection()
    init_db(conn)
    ensure_cache_table(conn)
    conn.execute("DELETE FROM ai_extraction_cache")
    conn.commit()

    text = "Apartment €1200, 2 bedrooms"
    first, usage1 = extract_listing(
        conn,
        source="eval",
        external_id="ok-cache",
        listing_text=text,
        client=_OkClient(),
    )
    assert first is not None
    assert usage1.input_tokens == 10

    class _NeverCalled(LLMClient):
        def complete(self, *, system: str, user: str) -> LLMResponse:
            raise AssertionError("should use cache")

    second, usage2 = extract_listing(
        conn,
        source="eval",
        external_id="ok-cache",
        listing_text=text,
        client=_NeverCalled(),
    )
    assert second is not None
    assert usage2.input_tokens == 0


def test_failed_criteria_parse_not_persisted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from config import paths

    search = tmp_path / "search.json"
    search.write_text(
        json.dumps({"cities": ["Amsterdam"], "nl_criteria": "pets OK"}),
        encoding="utf-8",
    )
    monkeypatch.setattr(paths, "get_search_path", lambda: search)

    result = parse_criteria("pets OK", client=_CriteriaFailClient(), persist=True)
    assert result is None
    data = json.loads(search.read_text(encoding="utf-8"))
    assert "ai_filters" not in data
    assert "ai_filters_criteria_hash" not in data