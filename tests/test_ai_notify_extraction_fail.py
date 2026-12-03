from __future__ import annotations

from ai.client import MockLLMClient
from ai.criteria import save_persisted_filters
from ai.notify_pipeline import CRITERIA_VERIFY_FAILED, enrich_listings_for_notify
from ai.schemas import ListingFilters
from db.db import get_connection, init_db
from scrapers.listing import Listing


def test_extraction_fail_still_alerts_with_criteria() -> None:
    save_persisted_filters("under 1800", ListingFilters(max_rent_eur=1800))
    client = MockLLMClient(responses=["not-json", "still-bad", "{{"])
    listing = Listing(
        "pararius",
        "x",
        "http://x",
        "Too expensive for filters",
        2500,
        "Amsterdam",
    )
    conn = get_connection()
    init_db(conn)
    enriched = enrich_listings_for_notify(
        conn,
        [listing],
        client=client,
    )
    assert len(enriched) == 1
    assert enriched[0].why_match == CRITERIA_VERIFY_FAILED
    assert enriched[0].extracted is None


def test_extraction_timeout_still_alerts() -> None:
    save_persisted_filters("under 1800", ListingFilters(max_rent_eur=1800))
    client = MockLLMClient(fail_with_timeout=True)
    listing = Listing("pararius", "x", "http://x", "Flat", 2500, "Amsterdam")
    conn = get_connection()
    init_db(conn)
    enriched = enrich_listings_for_notify(conn, [listing], client=client)
    assert len(enriched) == 1
    assert enriched[0].why_match == CRITERIA_VERIFY_FAILED