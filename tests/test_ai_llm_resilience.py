from __future__ import annotations

import logging
from unittest.mock import MagicMock, patch

import httpx
import pytest
from ai.client import AnthropicClient
from ai.config import AIConfig
from ai.criteria import save_persisted_filters
from ai.extraction import extract_listing
from ai.notify_pipeline import CRITERIA_VERIFY_FAILED, enrich_listings_for_notify
from ai.schemas import ListingFilters
from config.load import SourceConfig
from db.db import get_connection, init_db
from scrapers.listing import Listing
from services.scrape_runner import scrape_and_store
from tests.test_parsers import PARARIUS_HTML


def _http_client_raises(status: int) -> MagicMock:
    response = httpx.Response(
        status,
        text=f'{{"type":"error","error":{{"message":"status {status}"}}}}',
        request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"),
    )
    mock_http = MagicMock()
    mock_http.post.return_value = response
    mock_http.__enter__ = lambda self: self
    mock_http.__exit__ = lambda *args: None
    return mock_http


class _ErrorLLMClient:
    def __init__(self, exc: BaseException) -> None:
        self.exc = exc

    def complete(self, *, system: str, user: str):
        raise self.exc


@pytest.mark.parametrize("status", [401, 429, 529])
def test_anthropic_http_errors_log_error(caplog, status: int) -> None:
    config = AIConfig(
        api_key="test-key",
        model="claude-haiku-4-5-20251001",
        timeout_sec=5,
        max_output_tokens=128,
        fetch_detail_pages=False,
    )
    client = AnthropicClient(config)
    with caplog.at_level(logging.ERROR, logger="easyhouse.ai"):
        with patch("ai.client.httpx.Client", return_value=_http_client_raises(status)):
            with pytest.raises(httpx.HTTPStatusError):
                client.complete(system="sys", user="user")
    assert any(r.levelno >= logging.ERROR for r in caplog.records)


@pytest.mark.parametrize("status", [401, 429, 529])
def test_extraction_survives_http_errors(caplog, status: int) -> None:
    err = httpx.HTTPStatusError(
        "fail",
        request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"),
        response=httpx.Response(status, text="err"),
    )
    conn = get_connection()
    init_db(conn)
    with caplog.at_level(logging.ERROR, logger="easyhouse.ai"):
        result, _ = extract_listing(
            conn,
            source="pararius",
            external_id="1",
            listing_text="Rent €1000",
            client=_ErrorLLMClient(err),
            config=AIConfig(
                api_key="k",
                model="m",
                timeout_sec=5,
                max_output_tokens=256,
                fetch_detail_pages=False,
            ),
        )
    assert result is None
    assert any(r.levelno >= logging.ERROR for r in caplog.records)


def test_network_error_logged_and_extraction_returns_none(caplog) -> None:
    conn = get_connection()
    init_db(conn)
    err = httpx.ConnectError("connection refused")
    with caplog.at_level(logging.ERROR, logger="easyhouse.ai"):
        with patch("ai.client.httpx.Client") as client_cls:
            client_cls.side_effect = err
            anthropic = AnthropicClient(
                AIConfig(
                    api_key="k",
                    model="m",
                    timeout_sec=5,
                    max_output_tokens=256,
                    fetch_detail_pages=False,
                )
            )
            with pytest.raises(httpx.ConnectError):
                anthropic.complete(system="s", user="u")
    assert any("request failed" in r.message for r in caplog.records)

    with caplog.at_level(logging.ERROR, logger="easyhouse.ai"):
        result, _ = extract_listing(
            conn,
            source="x",
            external_id="1",
            listing_text="text",
            client=_ErrorLLMClient(err),
            config=AIConfig(
                api_key="k",
                model="m",
                timeout_sec=5,
                max_output_tokens=256,
                fetch_detail_pages=False,
            ),
        )
    assert result is None


@pytest.mark.parametrize("status", [401, 429, 529])
def test_notify_keeps_listing_when_extraction_fails(status: int) -> None:
    save_persisted_filters("under 5000", ListingFilters(max_rent_eur=5000))
    err = httpx.HTTPStatusError(
        "fail",
        request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"),
        response=httpx.Response(status, text="err"),
    )
    listing = Listing("pararius", "1", "http://x", "Flat", 2000, "Amsterdam")
    conn = get_connection()
    init_db(conn)
    enriched = enrich_listings_for_notify(
        conn,
        [listing],
        client=_ErrorLLMClient(err),
    )
    assert len(enriched) == 1
    assert enriched[0].why_match == CRITERIA_VERIFY_FAILED


@patch("scrapers.pagination.fetch_html", return_value=PARARIUS_HTML)
@patch("notify.notify_email")
def test_scrape_runner_survives_llm_http_error(mock_notify, _fetch) -> None:
    err = httpx.HTTPStatusError(
        "fail",
        request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"),
        response=httpx.Response(429, text="rate limited"),
    )

    def boom(*, system: str, user: str):
        raise err

    class Client:
        complete = boom

    config = AIConfig(
        api_key="k",
        model="m",
        timeout_sec=5,
        max_output_tokens=256,
        fetch_detail_pages=False,
    )
    conn = get_connection()
    init_db(conn)
    source = SourceConfig(
        id="pararius",
        name="Pararius",
        type="pararius",
        url="https://www.pararius.com/apartments/amsterdam",
        enabled=True,
    )
    save_persisted_filters("under 5000", ListingFilters(max_rent_eur=5000))
    with patch("ai.notify_pipeline.load_ai_config", return_value=config):
        with patch("ai.extraction.build_client", return_value=Client()):
            result = scrape_and_store(conn, source, max_pages=1, full_sync=False)
    assert result.parsed >= 1
    assert result.error is None