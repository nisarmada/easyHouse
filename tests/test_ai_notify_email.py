from __future__ import annotations

from unittest.mock import patch

from ai.notify_pipeline import EnrichedListing
from ai.red_flags import RedFlag
from ai.schemas import ExtractedListing
from db.db import get_connection, init_db
from notify import notify_new_listings
from notify.email import _format_listing_plain
from scrapers.listing import Listing


def test_format_includes_why_and_fields() -> None:
    listing = Listing("pararius", "1", "http://x", "Flat", 1500, "Amsterdam")
    flags = [RedFlag(category="income_requirement")]
    extracted = ExtractedListing(rent_eur=1500, bedrooms=2, red_flags=flags)
    item = EnrichedListing(
        listing=listing,
        extracted=extracted,
        why_match="€1,500/mo, 2 bedrooms",
        red_flags=["income_requirement"],
    )
    plain = _format_listing_plain(item)
    assert "Why:" in plain
    assert "2 bed" in plain
    assert "Red flags" in plain


@patch("notify.notify_email")
def test_notify_enrich_mock_llm(mock_notify) -> None:
    listing = Listing("pararius", "1", "http://x", "Flat", 1500, "Amsterdam")
    conn = get_connection()
    init_db(conn)

    def fake_enrich(connection, listings, client=None, **kwargs):
        return [
            EnrichedListing(
                listing=listings[0],
                extracted=ExtractedListing(rent_eur=1500, bedrooms=2, red_flags=[]),
                why_match="€1,500/mo, 2 bedrooms",
            )
        ]

    with patch(
        "ai.notify_pipeline.enrich_listings_for_notify",
        side_effect=fake_enrich,
    ) as enrich_mock:
        notify_new_listings([listing])
    enrich_mock.assert_called_once()
    mock_notify.assert_called_once()
    enriched = mock_notify.call_args[0][0]
    assert enriched[0].why_match.startswith("€")


def test_rendered_email_body_sample() -> None:
    listing = Listing("pararius", "1", "http://example.invalid/p", "Krammerstraat", 1650, "Amsterdam")
    extracted = ExtractedListing(
        rent_eur=1650,
        bedrooms=2,
        surface_m2=65,
        furnished=False,
        pets_allowed=False,
        red_flags=[],
    )
    why = (
        "€1,650 (max €1,800), 2 beds, no pets (you asked for pets OK), metro unknown"
    )
    item = EnrichedListing(
        listing=listing,
        extracted=extracted,
        why_match=why + "\nHeads up: pets mismatch, near metro unknown",
        red_flags=[],
        include_in_notify=True,
    )
    block = _format_listing_plain(item)
    assert len(why) <= 140
    full_plain_email = "1 new listing\n\n" + block
    assert "Krammerstraat" in full_plain_email
    assert "Heads up:" in full_plain_email
    assert full_plain_email.count("Why:") == 1