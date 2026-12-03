from __future__ import annotations

import hashlib
import json
import sqlite3

from ai.schemas import ExtractedListing


def ensure_cache_table(conn: sqlite3.Connection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS ai_extraction_cache (
            cache_key       TEXT PRIMARY KEY,
            content_hash    TEXT NOT NULL,
            extracted_json  TEXT NOT NULL,
            updated_at      TEXT NOT NULL DEFAULT (datetime('now'))
        )
    """)


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def cache_key(source: str, external_id: str) -> str:
    return f"{source}:{external_id}"


def get_cached_extraction(
    conn: sqlite3.Connection,
    *,
    source: str,
    external_id: str,
    text_hash: str,
) -> ExtractedListing | None:
    ensure_cache_table(conn)
    key = cache_key(source, external_id)
    row = conn.execute(
        "SELECT content_hash, extracted_json FROM ai_extraction_cache WHERE cache_key = ?",
        (key,),
    ).fetchone()
    if row is None:
        return None
    if row["content_hash"] != text_hash:
        return None
    try:
        data = json.loads(row["extracted_json"])
        return ExtractedListing.model_validate(data)
    except Exception:
        return None


def put_cached_extraction(
    conn: sqlite3.Connection,
    *,
    source: str,
    external_id: str,
    text_hash: str,
    extracted: ExtractedListing,
) -> None:
    ensure_cache_table(conn)
    key = cache_key(source, external_id)
    conn.execute(
        """
        INSERT INTO ai_extraction_cache (cache_key, content_hash, extracted_json, updated_at)
        VALUES (?, ?, ?, datetime('now'))
        ON CONFLICT(cache_key) DO UPDATE SET
            content_hash = excluded.content_hash,
            extracted_json = excluded.extracted_json,
            updated_at = datetime('now')
        """,
        (key, text_hash, extracted.model_dump_json()),
    )