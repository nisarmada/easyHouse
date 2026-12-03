from __future__ import annotations

import json
from unittest.mock import patch

from ai.client import MockLLMClient
from ai.config import AIConfig
from config.load import SourceConfig
from db.db import get_connection, init_db
from notify.email import _format_listing_plain
from services.scrape_runner import scrape_and_store
from tests.test_parsers import PARARIUS_HTML

EXTRACT_JSON = json.dumps(
    {
        "rent_eur": 3100,
        "bedrooms": 2,
        "surface_m2": 75,
        "furnished": True,
        "red_flags": [],
    }
)


@patch("scrapers.pagination.fetch_html", return_value=PARARIUS_HTML)
@patch("notify.notify_email")
def test_scrape_fixture_notify_contains_ai_fields(mock_notify, _fetch) -> None:
    conn = get_connection()
    init_db(conn)
    source = SourceConfig(
        id="pararius",
        name="Pararius",
        type="pararius",
        url="https://www.pararius.com/apartments/amsterdam",
        enabled=True,
    )
    client = MockLLMClient(responses=[EXTRACT_JSON])
    config = AIConfig(
        api_key="k",
        model="mock",
        timeout_sec=5,
        max_output_tokens=512,
        fetch_detail_pages=False,
    )
    with patch("ai.notify_pipeline.load_ai_config", return_value=config):
        with patch("ai.extraction.build_client", return_value=client):
            scrape_and_store(conn, source, max_pages=1, full_sync=False)

    mock_notify.assert_called_once()
    enriched = mock_notify.call_args[0][0]
    assert len(enriched) >= 1
    plain = _format_listing_plain(enriched[0])
    assert "2 bed" in plain or "3100" in plain