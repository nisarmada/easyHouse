from __future__ import annotations

from ai.eval_scoring import EVALS_SCORED_FIELDS, field_comparable, field_match
from ai.schemas import ExtractedListing


def test_all_schema_fields_are_scored() -> None:
    assert set(EVALS_SCORED_FIELDS) == set(ExtractedListing.model_fields.keys())
    for field in (
        "deposit_eur",
        "minimum_income_eur",
        "available_date",
        "furnished",
        "red_flags",
    ):
        assert field in EVALS_SCORED_FIELDS


def test_field_comparable_when_model_fills_unlabeled() -> None:
    expected = {"rent_eur": 1000}
    actual = ExtractedListing(rent_eur=1000, deposit_eur=2000, red_flags=[])
    assert field_comparable(expected, actual, "deposit_eur")
    assert not field_match(expected, actual, "deposit_eur")