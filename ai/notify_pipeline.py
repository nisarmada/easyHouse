from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass, field

from scrapers.listing import Listing

from ai.config import load_ai_config
from ai.criteria import get_active_filters
from ai.detail_text import fetch_listing_text
from ai.extraction import extract_listing
from ai.matching import match_listing
from ai.schemas import ExtractedListing

logger = logging.getLogger("easyhouse.ai")

CRITERIA_VERIFY_FAILED = "Could not verify against your criteria"


@dataclass
class EnrichedListing:
    listing: Listing
    extracted: ExtractedListing | None = None
    why_match: str = ""
    red_flags: list[str] = field(default_factory=list)
    include_in_notify: bool = True


def enrich_listings_for_notify(
    conn: sqlite3.Connection,
    listings: list[Listing],
    *,
    client=None,
) -> list[EnrichedListing]:
    config = load_ai_config()
    filters = get_active_filters(conn, client=client, config=config)
    results: list[EnrichedListing] = []

    for listing in listings:
        extracted: ExtractedListing | None = None
        if config.enabled or client is not None:
            try:
                text = fetch_listing_text(
                    listing, fetch_detail=config.fetch_detail_pages
                )
                extracted, _usage = extract_listing(
                    conn,
                    source=listing.source,
                    external_id=listing.external_id,
                    listing_text=text,
                    client=client,
                    config=config,
                )
            except Exception as exc:
                logger.warning(
                    "AI enrich failed for %s %s: %s",
                    listing.source,
                    listing.external_id,
                    exc,
                )

        match = match_listing(listing, extracted, filters)
        ai_active = config.enabled or client is not None
        extraction_attempted = ai_active

        if filters is not None and extracted is None and extraction_attempted:
            include = True
            why = CRITERIA_VERIFY_FAILED
            flags = []
        else:
            include = match.matched if filters is not None else True
            why = match.why_match if (ai_active or filters) else ""
            if match.soft_warnings and include:
                heads_up = ", ".join(match.soft_warnings)
                why = f"{why}\nHeads up: {heads_up}"
            flags = match.red_flags if ai_active else []

        if filters and extracted is not None and not match.matched:
            logger.info(
                "AI filter skip: %s — %s",
                listing.title,
                match.why_match,
            )

        results.append(
            EnrichedListing(
                listing=listing,
                extracted=extracted,
                why_match=why,
                red_flags=flags,
                include_in_notify=include,
            )
        )

    return [item for item in results if item.include_in_notify]