#!/usr/bin/env python3
"""Smoke failure paths; never prints secrets."""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

logging.basicConfig(level=logging.DEBUG, format="%(levelname)s %(name)s %(message)s")
logger = logging.getLogger("e2e")


class _ErrorLLMClient:
    def __init__(self, exc: BaseException) -> None:
        self.exc = exc

    def complete(self, *, system: str, user: str):
        raise self.exc


def _key_set() -> bool:
    from config.env import load_dotenv

    load_dotenv(ROOT / ".env")
    return bool(
        os.environ.get("EASYHOUSE_ANTHROPIC_API_KEY", "").strip()
        or os.environ.get("ANTHROPIC_API_KEY", "").strip()
    )


def bad_key_extract() -> None:
    import httpx

    print("\n=== bad API key (401 expected) ===")
    os.environ["EASYHOUSE_ANTHROPIC_API_KEY"] = "sk-ant-api03-invalid-on-purpose"
    os.environ.pop("ANTHROPIC_API_KEY", None)
    from ai.config import AIConfig
    from ai.extraction import extract_listing
    from db.db import get_connection, init_db

    conn = get_connection()
    init_db(conn)
    config = AIConfig(
        api_key="sk-ant-api03-invalid-on-purpose",
        model="claude-haiku-4-5-20251001",
        timeout_sec=30,
        max_output_tokens=512,
        fetch_detail_pages=False,
    )
    result, _ = extract_listing(
        conn,
        source="smoke",
        external_id="bad-key",
        listing_text="Rent €1200, 2 bedrooms, Amsterdam",
        config=config,
    )
    print(f"extract result: {result}")
    from ai.criteria import save_persisted_filters
    from ai.notify_pipeline import enrich_listings_for_notify
    from ai.schemas import ListingFilters
    from scrapers.listing import Listing

    save_persisted_filters("under 2000", ListingFilters(max_rent_eur=2000))
    enriched = enrich_listings_for_notify(
        conn,
        [Listing("p", "1", "http://x", "T", 1200, "Amsterdam")],
        client=_ErrorLLMClient(
            httpx.HTTPStatusError(
                "401",
                request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"),
                response=httpx.Response(401, text="auth"),
            )
        ),
    )
    print(f"notify count after bad extract: {len(enriched)}")
    if enriched:
        print(f"why_match: {enriched[0].why_match}")
    else:
        print("unexpected: listing dropped on bad key with nl_criteria set")


def no_key_plain() -> None:
    print("\n=== no API key (legacy plain path) ===")
    for name in ("EASYHOUSE_ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY"):
        os.environ.pop(name, None)
    from ai.config import load_ai_config

    cfg = load_ai_config()
    print(f"ai enabled: {cfg.enabled}")
    from ai.notify_pipeline import enrich_listings_for_notify
    from db.db import get_connection, init_db
    from scrapers.listing import Listing

    conn = get_connection()
    init_db(conn)
    enriched = enrich_listings_for_notify(
        conn, [Listing("p", "1", "http://x", "Flat", 1200, "Amsterdam")]
    )
    print(f"enriched: {len(enriched)}, why empty: {not enriched[0].why_match if enriched else 'n/a'}")


def main() -> int:
    had_key = _key_set()
    print(f"key in .env before smoke: {'set' if had_key else 'unset'}")
    bad_key_extract()
    no_key_plain()
    if had_key:
        from config.env import load_dotenv

        load_dotenv(ROOT / ".env")
    print("\nDone (reloaded .env if present).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())