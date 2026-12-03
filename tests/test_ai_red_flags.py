from __future__ import annotations

import json

import pytest
from ai.extraction import extract_listing
from ai.prompts import EXTRACTION_SYSTEM
from ai.red_flags import (
    PROMPT_LEAK_MARKERS,
    RedFlag,
    red_flag_contains_prompt_text,
    validate_red_flags_no_prompt_leak,
)
from ai.schemas import ExtractedListing
from db.db import get_connection, init_db


def test_red_flags_reject_prompt_leak_in_note() -> None:
    with pytest.raises(ValueError, match="prompt text"):
        ExtractedListing.model_validate(
            {
                "red_flags": [
                    {
                        "category": "extra_utilities",
                        "note": "material risks from listing",
                    }
                ]
            }
        )


def test_red_flags_allow_valid_category() -> None:
    m = ExtractedListing.model_validate(
        {"red_flags": [{"category": "income_requirement", "note": None}]}
    )
    assert m.red_flags[0].category == "income_requirement"


def test_prompt_markers_not_in_system_categories() -> None:
    for cat in (
        "income_requirement",
        "temporary_lease",
        "no_house_sharing",
        "shared_with_landlord",
        "student_only",
        "extra_utilities",
        "administration_fee",
    ):
        for marker in PROMPT_LEAK_MARKERS:
            assert marker not in cat


def test_extraction_output_never_contains_prompt_fragments() -> None:
    """Post-condition on successful extraction (mocked)."""
    from ai.client import MockLLMClient

    body = json.dumps(
        {
            "rent_eur": 1200,
            "red_flags": [{"category": "student_only", "note": None}],
        }
    )
    client = MockLLMClient(responses=[body])
    conn = get_connection()
    init_db(conn)
    extracted, _ = extract_listing(
        conn,
        source="eval",
        external_id="rf",
        listing_text="Student housing only",
        client=client,
    )
    assert extracted is not None
    validate_red_flags_no_prompt_leak(extracted.red_flags)
    for flag in extracted.red_flags:
        blob = f"{flag.category} {flag.note or ''}".lower()
        for marker in PROMPT_LEAK_MARKERS:
            assert marker not in blob
        for line in EXTRACTION_SYSTEM.lower().splitlines():
            if len(line) > 48 and line.strip() in blob:
                pytest.fail(f"red_flag echoed prompt line: {line!r}")


def test_red_flag_leak_detector() -> None:
    flags = [RedFlag(category="extra_utilities", note="one phrase per distinct risk")]
    assert red_flag_contains_prompt_text(flags)