from __future__ import annotations

import logging
import sqlite3

from ai.cache import content_hash, get_cached_extraction, put_cached_extraction
from ai.client import LLMClient, build_client
from ai.config import AIConfig, load_ai_config
from ai.llm_json import call_with_validation
from ai.prompts import EXTRACTION_SYSTEM, extraction_user_prompt
from ai.schemas import ExtractedListing, LLMUsage

logger = logging.getLogger("easyhouse.ai")


def extract_listing(
    conn: sqlite3.Connection,
    *,
    source: str,
    external_id: str,
    listing_text: str,
    client: LLMClient | None = None,
    config: AIConfig | None = None,
) -> tuple[ExtractedListing | None, LLMUsage]:
    config = config or load_ai_config()
    if not config.enabled and client is None:
        return None, LLMUsage()

    text_hash = content_hash(listing_text)
    cached = get_cached_extraction(
        conn, source=source, external_id=external_id, text_hash=text_hash
    )
    if cached is not None:
        return cached, LLMUsage()

    llm = build_client(config, client)
    if llm is None:
        return None, LLMUsage()

    extracted, usage = call_with_validation(
        llm,
        system=EXTRACTION_SYSTEM,
        user=extraction_user_prompt(listing_text),
        model=ExtractedListing,
        max_retries=config.max_retries,
    )
    if extracted is not None:
        put_cached_extraction(
            conn,
            source=source,
            external_id=external_id,
            text_hash=text_hash,
            extracted=extracted,
        )
        logger.info(
            "AI extract ok source=%s id=%s tokens in=%s out=%s latency_ms=%.0f",
            source,
            external_id,
            usage.input_tokens,
            usage.output_tokens,
            usage.latency_ms,
        )
    return extracted, usage