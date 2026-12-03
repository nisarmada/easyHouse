from __future__ import annotations

import json

from ai.client import MockLLMClient
from ai.criteria import save_persisted_filters
from ai.notify_pipeline import enrich_listings_for_notify
from ai.schemas import ListingFilters
from db.db import get_connection, init_db
from scrapers.listing import Listing


def test_soft_pets_mismatch_still_notifies() -> None:
    save_persisted_filters(
        "under 2000, 2 bed, pets OK",
        ListingFilters(max_rent_eur=2000, min_bedrooms=2, pets_allowed=True),
    )

    def handler(system, user):
        del system
        if "User criteria" in user:
            return json.dumps(
                {"max_rent_eur": 2000, "min_bedrooms": 2, "pets_allowed": True}
            )
        return json.dumps(
            {
                "rent_eur": 1800,
                "bedrooms": 2,
                "pets_allowed": False,
                "red_flags": [],
            }
        )

    client = MockLLMClient(responses=[])
    client.handler = handler
    listings = [
        Listing("pararius", "soft-pets", "http://x", "Krammerstraat", 1800, "Amsterdam"),
    ]
    conn = get_connection()
    init_db(conn)
    enriched = enrich_listings_for_notify(conn, listings, client=client)
    assert len(enriched) == 1
    assert "Heads up:" in enriched[0].why_match
    assert "pets mismatch" in enriched[0].why_match


def test_hard_rent_mismatch_drops() -> None:
    save_persisted_filters("under 1000", ListingFilters(max_rent_eur=1000))

    client = MockLLMClient(
        responses=[
            json.dumps({"max_rent_eur": 1000}),
            json.dumps({"rent_eur": 1500, "red_flags": []}),
        ]
    )
    listings = [
        Listing("pararius", "expensive", "http://x", "Too much", 1500, "Amsterdam"),
    ]
    conn = get_connection()
    init_db(conn)
    enriched = enrich_listings_for_notify(conn, listings, client=client)
    assert enriched == []