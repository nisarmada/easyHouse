#!/usr/bin/env python3
"""Print mock sample notifications from the Pararius test fixture."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ai.client import MockLLMClient
from ai.config import AIConfig
from ai.criteria import save_persisted_filters
from ai.matching import match_listing
from ai.notify_pipeline import EnrichedListing, enrich_listings_for_notify
from ai.schemas import ExtractedListing, ListingFilters
from db.db import get_connection, init_db
from notify.email import _format_listing_plain
from scrapers.pararius import parse_listings
from tests.test_parsers import PARARIUS_HTML

EXTRACT_NO_PETS = {
    "rent_eur": 3100,
    "deposit_eur": 3100,
    "bedrooms": 2,
    "surface_m2": 72,
    "furnished": True,
    "pets_allowed": False,
    "red_flags": [{"category": "income_requirement", "note": None}],
}

BANNER = (
    "=== MOCK-GENERATED SAMPLE (not from live API or production scrape) ===\n"
    "Criteria: 2 bedrooms, under 3500, pets OK\n"
)


def main() -> None:
    filters = ListingFilters(max_rent_eur=3500, min_bedrooms=2, pets_allowed=True)
    save_persisted_filters("2 bedrooms, under 3500, pets OK", filters)
    listings = parse_listings(PARARIUS_HTML, city="Amsterdam")
    if not listings:
        raise SystemExit("No listings parsed from fixture")
    listing = listings[0]
    extracted = ExtractedListing.model_validate({**EXTRACT_NO_PETS, "red_flags": EXTRACT_NO_PETS["red_flags"]})

    match = match_listing(listing, extracted, filters)
    print(BANNER)
    print("--- Filter check (extraction succeeded) ---")
    print(f"Matched: {match.matched}")
    print(f"Why: {match.why_match}")
    print()

    client = MockLLMClient(responses=[json.dumps(EXTRACT_NO_PETS)])
    config = AIConfig(
        api_key="k",
        model="mock",
        timeout_sec=5,
        max_output_tokens=512,
        fetch_detail_pages=False,
    )
    conn = get_connection()
    init_db(conn)
    with patch("ai.notify_pipeline.load_ai_config", return_value=config):
        enriched = enrich_listings_for_notify(conn, [listing], client=client)

    print("--- Alert pipeline ---")
    if not enriched:
        print(
            "No email would be sent (listing filtered out by criteria). "
            "Body if it had matched:"
        )
        item = EnrichedListing(
            listing=listing,
            extracted=extracted,
            why_match=match.why_match,
            red_flags=match.red_flags,
            include_in_notify=False,
        )
        print(_format_listing_plain(item))
    else:
        print("Notification body (mock):")
        print(_format_listing_plain(enriched[0]))


if __name__ == "__main__":
    main()