"""Scoring rules: see docs/EVAL_SCORING.md."""

from __future__ import annotations

from ai.red_flags import legacy_strings_to_flag_set, normalize_flag_set
from ai.schemas import ExtractedListing

MIN_JUDGEMENT_N = 5

# Every field on ExtractedListing is eligible for scoring.
EVALS_SCORED_FIELDS: tuple[str, ...] = tuple(ExtractedListing.model_fields.keys())

# Alias labels for eval reports (all schema fields are scored when comparable).
FIELD_LABELS: dict[str, str] = {
    "rent_eur": "monthly rent",
    "deposit_eur": "deposit",
    "bedrooms": "bedrooms",
    "surface_m2": "surface m²",
    "furnished": "furnished",
    "pets_allowed": "pets allowed",
    "available_date": "available date",
    "minimum_income_eur": "minimum income",
    "address": "address",
    "neighbourhood": "neighbourhood",
    "red_flags": "red flags",
}


def field_comparable(expected: dict, extracted: ExtractedListing, field: str) -> bool:
    """Score when expected asserts a value or the model output a value."""
    exp = expected.get(field)
    got = getattr(extracted, field)
    if field == "red_flags":
        if exp in (None, []) and got in (None, []):
            return False
        return True
    if exp is None and got in (None, []):
        return False
    return True


def field_match(expected: dict, actual: ExtractedListing, field: str) -> bool:
    exp = expected.get(field)
    got = getattr(actual, field)
    if field == "red_flags":
        exp_set = legacy_strings_to_flag_set(list(exp or []))
        got_set = normalize_flag_set(got)
        if exp_set == got_set:
            return True
        exp_cats = sorted({c for c, _ in exp_set})
        got_cats = sorted({f.category for f in got})
        if exp_cats != got_cats:
            return False
        for cat, note in exp_set:
            if note is None:
                continue
            if not any(
                f.category == cat and f.note and note.lower() in f.note.lower() for f in got
            ):
                return False
        return not any(
            f.category not in exp_cats for f in got
        )
    if field == "surface_m2" and exp is not None and got is not None:
        return abs(float(exp) - float(got)) < 0.01
    return exp == got