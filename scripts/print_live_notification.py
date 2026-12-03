#!/usr/bin/env python3
"""Live LLM notification sample (real Anthropic; never prints secrets)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config.env import load_dotenv

load_dotenv(ROOT / ".env")

from ai.config import AIConfig, load_ai_config
from ai.criteria import parse_criteria
from ai.detail_text import html_to_plain_text
from ai.extraction import extract_listing
from ai.matching import match_listing
from ai.notify_pipeline import CRITERIA_VERIFY_FAILED, EnrichedListing
from db.db import get_connection, init_db
from notify.email import _format_listing_plain
from scrapers.pararius import parse_listings
from tests.test_parsers import PARARIUS_HTML

NL_CRITERIA = "2 bedrooms, under 1800, near a metro, pets OK"
DETAIL_FIXTURE = ROOT / "evals" / "fixtures" / "pararius_krammerstraat_detail.html"


def main() -> int:
    config = load_ai_config()
    print("=== LIVE API NOTIFICATION SAMPLE ===")
    print(f"Criteria: {NL_CRITERIA}")
    print(f"Model: {config.model}")
    print(f"API key loaded: {'yes' if config.enabled else 'no'}")
    print(f"Detail fixture: {DETAIL_FIXTURE.name}")
    if not config.enabled:
        print("Cannot call Anthropic (no key).", file=sys.stderr)
        return 1

    conn = get_connection()
    init_db(conn)
    no_fetch = AIConfig(
        api_key=config.api_key,
        model=config.model,
        timeout_sec=config.timeout_sec,
        max_output_tokens=config.max_output_tokens,
        fetch_detail_pages=False,
    )

    parsed = parse_criteria(NL_CRITERIA, config=no_fetch, persist=True)
    if parsed is None:
        print("Criteria parse: FAILED", file=sys.stderr)
        return 1
    filters = parsed.filters
    print("Criteria parse: OK")

    listings = parse_listings(PARARIUS_HTML, city="Amsterdam")
    listing = listings[0]
    # Title from scraper only (no metro / demo text injected).
    listing_text = html_to_plain_text(DETAIL_FIXTURE.read_text(encoding="utf-8"))
    print(f"Listing title: {listing.title!r}")

    extracted, usage = extract_listing(
        conn,
        source=listing.source,
        external_id=listing.external_id,
        listing_text=listing_text,
        config=no_fetch,
    )
    conn.commit()
    print(
        f"Extraction latency_ms: {usage.latency_ms:.0f}, "
        f"tokens in/out: {usage.input_tokens}/{usage.output_tokens}"
    )

    if extracted is None:
        print(f"Extraction failed — notify fallback: {CRITERIA_VERIFY_FAILED}")
        item = EnrichedListing(
            listing=listing,
            extracted=None,
            why_match=CRITERIA_VERIFY_FAILED,
            include_in_notify=True,
        )
        print(_format_listing_plain(item))
        return 0

    match = match_listing(listing, extracted, filters)
    why = match.why_match
    if match.soft_warnings and match.matched:
        why = f"{why}\nHeads up: {', '.join(match.soft_warnings)}"
    print(f"Hard criteria pass (notify): {match.matched}")
    print(f"Soft warnings: {match.soft_warnings or 'none'}")
    print(f"Why ({len(why)} chars): {why}")
    print()
    item = EnrichedListing(
        listing=listing,
        extracted=extracted,
        why_match=why,
        red_flags=match.red_flags,
        include_in_notify=match.matched,
    )
    print("Full notification body:")
    print(_format_listing_plain(item))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())