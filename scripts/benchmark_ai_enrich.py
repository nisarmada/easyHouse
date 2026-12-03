#!/usr/bin/env python3
"""Wall-clock enrich for one new listing: detail fetch off vs on (fixture page)."""

from __future__ import annotations

import sys
import time
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config.env import load_dotenv

load_dotenv(ROOT / ".env")

from ai.config import AIConfig, load_ai_config
from ai.detail_text import html_to_plain_text, listing_fallback_text
from ai.notify_pipeline import enrich_listings_for_notify
from db.db import get_connection, init_db
from scrapers.listing import Listing
from scrapers.pararius import parse_listings
from tests.test_parsers import PARARIUS_HTML

FIXTURE = ROOT / "evals" / "fixtures" / "pararius_krammerstraat_detail.html"
DETAIL_PLAIN = html_to_plain_text(FIXTURE.read_text(encoding="utf-8"))


def _timed_enrich(*, fetch_detail_pages: bool) -> tuple[float, int]:
    base = load_ai_config()
    if not base.enabled:
        return 0.0, 0
    listing = parse_listings(PARARIUS_HTML, city="Amsterdam")[0]
    cfg = AIConfig(
        api_key=base.api_key,
        model=base.model,
        timeout_sec=base.timeout_sec,
        max_output_tokens=base.max_output_tokens,
        fetch_detail_pages=fetch_detail_pages,
    )
    from ai.cache import ensure_cache_table

    conn = get_connection()
    init_db(conn)
    ensure_cache_table(conn)
    conn.execute("DELETE FROM ai_extraction_cache WHERE cache_key LIKE ?", (f"{listing.source}:%",))
    conn.commit()

    def _fetch(lst: Listing, *, fetch_detail: bool) -> str:
        if fetch_detail:
            return DETAIL_PLAIN
        return listing_fallback_text(lst)

    with (
        patch("ai.notify_pipeline.load_ai_config", return_value=cfg),
        patch("ai.detail_text.fetch_listing_text", side_effect=_fetch),
    ):
        started = time.perf_counter()
        enrich_listings_for_notify(conn, [listing])
        conn.commit()
        ms = (time.perf_counter() - started) * 1000
    tokens = 0  # filled from logs if needed
    return ms, tokens


def main() -> int:
    import os
    import tempfile

    from config import paths

    tmp = Path(tempfile.mkdtemp(prefix="easyhouse-bench-"))
    paths.set_user_data_dir(tmp)
    os.environ["EASYHOUSE_HOME"] = str(tmp)
    off_ms, _ = _timed_enrich(fetch_detail_pages=False)
    on_ms, _ = _timed_enrich(fetch_detail_pages=True)
    print("One listing, enrich_listings_for_notify (live LLM + cache cleared each run)")
    print(f"  EASYHOUSE_AI_FETCH_DETAILS=false: {off_ms:.0f} ms")
    print(f"  EASYHOUSE_AI_FETCH_DETAILS=true:  {on_ms:.0f} ms (fixture detail HTML)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())