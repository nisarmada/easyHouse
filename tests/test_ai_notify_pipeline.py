from __future__ import annotations

import json

from ai.client import MockLLMClient
from ai.criteria import save_persisted_filters
from ai.notify_pipeline import enrich_listings_for_notify
from ai.schemas import ListingFilters
from db.db import get_connection, init_db
from scrapers.listing import Listing


def test_pipeline_filters_with_criteria() -> None:
    save_persisted_filters(
        "under 1800",
        ListingFilters(max_rent_eur=1800),
    )
    client = MockLLMClient(
        responses=[
            json.dumps({"rent_eur": 2000, "red_flags": []}),
        ]
    )
    listings = [
        Listing("pararius", "a", "http://a", "Expensive", 2000, "Amsterdam"),
        Listing("pararius", "b", "http://b", "Cheap", 1200, "Amsterdam"),
    ]

    def handler(system, user):
        if "User criteria" in user:
            return json.dumps({"max_rent_eur": 1800, "neighbourhood_keywords": []})
        if "http://b" in user or "Cheap" in user:
            return json.dumps({"rent_eur": 1200, "red_flags": []})
        return json.dumps({"rent_eur": 2000, "red_flags": []})

    client.handler = handler

    conn = get_connection()
    init_db(conn)
    enriched = enrich_listings_for_notify(conn, listings, client=client)
    assert len(enriched) == 1
    assert enriched[0].listing.external_id == "b"
    assert enriched[0].why_match