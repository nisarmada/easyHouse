from __future__ import annotations

import pytest
from ai.schemas import ExtractedListing, ListingFilters
from pydantic import ValidationError


def test_extracted_listing_accepts_nulls() -> None:
    model = ExtractedListing.model_validate({"red_flags": []})
    assert model.rent_eur is None
    assert model.red_flags == []


def test_extracted_listing_rejects_bad_date() -> None:
    with pytest.raises(ValidationError):
        ExtractedListing.model_validate(
            {"available_date": "03/04/2026", "red_flags": []}
        )


def test_listing_filters_optional_fields() -> None:
    filters = ListingFilters.model_validate({})
    assert filters.max_rent_eur is None