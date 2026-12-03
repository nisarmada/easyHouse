from __future__ import annotations

import json

from ai.client import MockLLMClient
from ai.config import AIConfig
from ai.criteria import _criteria_hash, get_active_filters, save_persisted_filters
from ai.schemas import ListingFilters
from config.paths import get_search_path

from config import paths


def test_reparses_when_nl_criteria_text_changes() -> None:
    save_persisted_filters("under 1800", ListingFilters(max_rent_eur=1800))
    path = get_search_path()
    data = json.loads(path.read_text(encoding="utf-8"))
    data["nl_criteria"] = "under 1500, 2 bedrooms"
    data["ai_filters_criteria_hash"] = _criteria_hash("under 1800")
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    client = MockLLMClient(
        responses=[
            json.dumps(
                {
                    "max_rent_eur": 1500,
                    "min_bedrooms": 2,
                    "neighbourhood_keywords": [],
                }
            )
        ]
    )
    config = AIConfig(
        api_key="k",
        model="mock",
        timeout_sec=5,
        max_output_tokens=256,
        fetch_detail_pages=False,
    )
    filters = get_active_filters(client=client, config=config)
    assert filters is not None
    assert filters.max_rent_eur == 1500
    assert filters.min_bedrooms == 2
    assert len(client.calls) == 1

    stored = json.loads(path.read_text(encoding="utf-8"))
    assert stored["ai_filters_criteria_hash"] == _criteria_hash("under 1500, 2 bedrooms")


def test_stale_hash_forces_reparse(monkeypatch) -> None:
    paths.ensure_user_data()
    path = paths.get_search_path()
    nl = "pets OK"
    path.write_text(
        json.dumps(
            {
                "city": "Amsterdam",
                "radius_km": 10,
                "nl_criteria": nl,
                "ai_filters": {"pets_allowed": True, "neighbourhood_keywords": []},
                "ai_filters_criteria_hash": "deadbeef",
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    client = MockLLMClient(
        responses=[json.dumps({"pets_allowed": True, "neighbourhood_keywords": []})]
    )
    config = AIConfig(
        api_key="k",
        model="mock",
        timeout_sec=5,
        max_output_tokens=256,
        fetch_detail_pages=False,
    )
    filters = get_active_filters(client=client, config=config)
    assert filters is not None
    assert len(client.calls) == 1