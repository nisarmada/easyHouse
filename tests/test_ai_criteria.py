from __future__ import annotations

import json

from ai.client import MockLLMClient
from ai.config import AIConfig
from ai.criteria import parse_criteria

from config import paths


def test_parse_criteria_persists(tmp_path, monkeypatch) -> None:
    search_file = tmp_path / "config" / "search.json"
    search_file.parent.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(paths, "get_search_path", lambda: search_file)
    monkeypatch.setattr("ai.criteria.get_search_path", lambda: search_file)
    paths.ensure_user_data()
    client = MockLLMClient(
        responses=[
            json.dumps(
                {
                    "max_rent_eur": 1800,
                    "min_bedrooms": 2,
                    "pets_allowed": True,
                    "near_metro": True,
                    "neighbourhood_keywords": [],
                }
            )
        ]
    )
    config = AIConfig(
        api_key="k",
        model="m",
        timeout_sec=5,
        max_output_tokens=256,
        fetch_detail_pages=False,
    )
    result = parse_criteria(
        "2 bedrooms, under 1800, near a metro, pets OK",
        client=client,
        config=config,
        persist=True,
    )
    assert result is not None
    assert result.filters.max_rent_eur == 1800
    assert result.filters.min_bedrooms == 2
    assert search_file.exists()