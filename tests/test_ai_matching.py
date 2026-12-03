from __future__ import annotations

from ai.matching import match_listing
from ai.schemas import ExtractedListing, ListingFilters
from scrapers.listing import Listing


def _listing(price: int | None = 1500) -> Listing:
    return Listing("pararius", "1", "http://x", "Test flat", price, "Amsterdam")


def test_match_max_rent() -> None:
    extracted = ExtractedListing(rent_eur=1900, bedrooms=2, red_flags=[])
    filters = ListingFilters(max_rent_eur=1800, min_bedrooms=2)
    result = match_listing(_listing(), extracted, filters)
    assert result.matched is False


def test_match_why_line() -> None:
    extracted = ExtractedListing(rent_eur=1700, bedrooms=2, pets_allowed=True, red_flags=[])
    filters = ListingFilters(max_rent_eur=1800, min_bedrooms=2, pets_allowed=True)
    result = match_listing(_listing(1700), extracted, filters)
    assert result.matched is True
    assert "€1,700" in result.why_match
    assert "2 bed" in result.why_match
    assert "pets OK" in result.why_match


def test_pets_mismatch_is_soft_warning() -> None:
    extracted = ExtractedListing(rent_eur=2000, bedrooms=2, pets_allowed=False, red_flags=[])
    filters = ListingFilters(max_rent_eur=3500, min_bedrooms=2, pets_allowed=True)
    result = match_listing(_listing(2000), extracted, filters)
    assert result.matched is True
    assert "pets mismatch" in result.soft_warnings
    assert "no pets (you asked for pets OK)" in result.why_match


def test_near_metro_unknown_when_not_in_text() -> None:
    extracted = ExtractedListing(
        rent_eur=1500, bedrooms=2, pets_allowed=True, red_flags=[]
    )
    filters = ListingFilters(
        max_rent_eur=1800, min_bedrooms=2, pets_allowed=True, near_metro=True
    )
    result = match_listing(_listing(1500), extracted, filters)
    assert result.matched is True
    assert "near metro unknown" in result.soft_warnings
    assert "metro unknown" in result.why_match


def test_no_filters_always_matches() -> None:
    result = match_listing(_listing(), None, None)
    assert result.matched is True