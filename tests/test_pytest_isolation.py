from __future__ import annotations

from ai.config import load_ai_config


def test_no_api_key_in_pytest() -> None:
    cfg = load_ai_config()
    assert cfg.api_key is None
    assert cfg.enabled is False
    assert cfg.fetch_detail_pages is False