from __future__ import annotations

import hashlib
import json
import sqlite3

from config.paths import get_search_path

from ai.client import LLMClient, build_client
from ai.config import AIConfig, load_ai_config
from ai.llm_json import call_with_validation
from ai.prompts import CRITERIA_SYSTEM, criteria_user_prompt
from ai.schemas import CriteriaParseResult, ListingFilters


def _criteria_hash(nl: str) -> str:
    return hashlib.sha256(nl.strip().encode("utf-8")).hexdigest()


def load_nl_criteria() -> str | None:
    path = get_search_path()
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    raw = data.get("nl_criteria")
    if not raw:
        return None
    text = str(raw).strip()
    return text or None


def load_persisted_filters() -> ListingFilters | None:
    path = get_search_path()
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    blob = data.get("ai_filters")
    if not blob:
        return None
    stored_hash = data.get("ai_filters_criteria_hash")
    nl = data.get("nl_criteria")
    if nl and stored_hash and stored_hash != _criteria_hash(str(nl)):
        return None
    try:
        return ListingFilters.model_validate(blob)
    except Exception:
        return None


def save_persisted_filters(nl_criteria: str, filters: ListingFilters) -> None:
    from config.paths import ensure_user_data

    ensure_user_data()
    path = get_search_path()
    data = {}
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
    data["nl_criteria"] = nl_criteria.strip()
    data["ai_filters"] = filters.model_dump()
    data["ai_filters_criteria_hash"] = _criteria_hash(nl_criteria)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def parse_criteria(
    nl_criteria: str,
    *,
    client: LLMClient | None = None,
    config: AIConfig | None = None,
    persist: bool = True,
) -> CriteriaParseResult | None:
    config = config or load_ai_config()
    if not nl_criteria.strip():
        return None
    if not config.enabled and client is None:
        return None

    llm = build_client(config, client)
    if llm is None:
        return None

    filters, usage = call_with_validation(
        llm,
        system=CRITERIA_SYSTEM,
        user=criteria_user_prompt(nl_criteria),
        model=ListingFilters,
        max_retries=config.max_retries,
    )
    if filters is None:
        return None
    if persist:
        save_persisted_filters(nl_criteria, filters)
    return CriteriaParseResult(filters=filters, usage=usage)


def get_active_filters(
    conn: sqlite3.Connection | None = None,
    *,
    client: LLMClient | None = None,
    config: AIConfig | None = None,
) -> ListingFilters | None:
    del conn  # reserved for future per-user criteria
    persisted = load_persisted_filters()
    if persisted is not None:
        return persisted
    nl = load_nl_criteria()
    if not nl:
        return None
    parsed = parse_criteria(nl, client=client, config=config, persist=True)
    return parsed.filters if parsed else None