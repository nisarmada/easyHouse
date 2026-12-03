from __future__ import annotations

import json

from ai.client import MockLLMClient
from ai.criteria import save_persisted_filters
from ai.matching import match_listing
from ai.notify_pipeline import enrich_listings_for_notify
from ai.schemas import ExtractedListing, ListingFilters
from db.db import get_connection, init_db
from scrapers.listing import Listing


def test_unknown_rent_still_notifies() -> None:
    extracted = ExtractedListing(rent_eur=None, bedrooms=2, red_flags=[])
    listing = Listing("pararius", "1", "http://x", "Flat", None, "Amsterdam")
    filters = ListingFilters(max_rent_eur=1800, min_bedrooms=2)
    result = match_listing(listing, extracted, filters)
    assert result.matched is True
    assert "could not verify max rent" in result.why_match


def test_known_rent_over_max_drops() -> None:
    extracted = ExtractedListing(rent_eur=2000, bedrooms=2, red_flags=[])
    filters = ListingFilters(max_rent_eur=1800, min_bedrooms=2)
    result = match_listing(_listing(), extracted, filters)
    assert result.matched is False


def _listing() -> Listing:
    return Listing("pararius", "1", "http://x", "Flat", 2000, "Amsterdam")


def test_pipeline_unknown_bedrooms_still_notifies() -> None:
    save_persisted_filters("2+ bed", ListingFilters(min_bedrooms=2))
    client = MockLLMClient(
        responses=[
            json.dumps({"rent_eur": 1500, "bedrooms": None, "red_flags": []}),
        ]
    )
    listing = Listing("pararius", "x", "http://x", "Flat", 1500, "Amsterdam")
    conn = get_connection()
    init_db(conn)
    enriched = enrich_listings_for_notify(conn, [listing], client=client)
    assert len(enriched) == 1
    assert "could not verify min bedrooms" in enriched[0].why_match