from __future__ import annotations

from ai.cache import content_hash, get_cached_extraction, put_cached_extraction
from ai.schemas import ExtractedListing
from db.db import get_connection, init_db


def test_cache_hits_same_hash_only() -> None:
    conn = get_connection()
    init_db(conn)
    extracted = ExtractedListing(rent_eur=1000, red_flags=[])
    text = "sample listing"
    put_cached_extraction(
        conn,
        source="pararius",
        external_id="abc",
        text_hash=content_hash(text),
        extracted=extracted,
    )
    conn.commit()
    hit = get_cached_extraction(
        conn,
        source="pararius",
        external_id="abc",
        text_hash=content_hash(text),
    )
    miss = get_cached_extraction(
        conn,
        source="pararius",
        external_id="abc",
        text_hash=content_hash(text + "!"),
    )
    assert hit is not None
    assert hit.rent_eur == 1000
    assert miss is None