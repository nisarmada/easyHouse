from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from config import paths

# Before any test imports load_ai_config(), keep .env and live keys out of pytest.
os.environ["EASYHOUSE_TESTING"] = "1"
os.environ.pop("EASYHOUSE_ANTHROPIC_API_KEY", None)
os.environ.pop("ANTHROPIC_API_KEY", None)
os.environ.setdefault("EASYHOUSE_AI_FETCH_DETAILS", "false")

_PY312_SKIP = {
    "test_verification_delivery.py",
    "test_verification_api_delivery.py",
}

_NETWORK_BLOCKED = False


def pytest_ignore_collect(collection_path: Path, config):  # noqa: ARG001
    if sys.version_info >= (3, 12) and collection_path.name in _PY312_SKIP:
        return True
    return False


@pytest.fixture(autouse=True)
def _isolated_user_data(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    home = tmp_path / "easyhouse-home"
    paths.set_user_data_dir(home)
    yield
    paths.set_user_data_dir(None)


@pytest.fixture(autouse=True)
def _mock_geocoding(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "geo.geocode.geocode_query",
        lambda conn, query: (52.3676, 4.9041),
    )
    monkeypatch.setattr(
        "geo.geocode.geocode_city",
        lambda conn, city: (52.3676, 4.9041),
    )
    monkeypatch.setattr(
        "geo.geocode.geocode_listing",
        lambda conn, **kwargs: (52.3676, 4.9041),
    )


@pytest.fixture(autouse=True)
def _no_secrets_no_network_no_sleep(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests never load .env, never see API keys, and must not hit the network."""
    monkeypatch.setenv("EASYHOUSE_TESTING", "1")
    monkeypatch.setenv("EASYHOUSE_AI_FETCH_DETAILS", "false")
    monkeypatch.delenv("EASYHOUSE_ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr("config.env.load_dotenv", lambda *args, **kwargs: None)

    def _noop_sleep(*_args, **_kwargs) -> None:
        return None

    monkeypatch.setattr("time.sleep", _noop_sleep)

    def _stub_fetch_html(url: str) -> str:
        return "<html><body><p>stub</p></body></html>"

    monkeypatch.setattr("scrapers.http.fetch_html", _stub_fetch_html)
    monkeypatch.setattr("scrapers.pagination.fetch_html", _stub_fetch_html)

    import httpx

    _real_post = httpx.Client.post

    def _guard_anthropic_post(self, *args, **kwargs):
        url = args[0] if args else kwargs.get("url", "")
        if "anthropic.com" in str(url):
            global _NETWORK_BLOCKED
            _NETWORK_BLOCKED = True
            raise RuntimeError("Anthropic HTTP blocked in tests")
        return _real_post(self, *args, **kwargs)

    monkeypatch.setattr(httpx.Client, "post", _guard_anthropic_post)


@pytest.fixture(autouse=True)
def _reset_network_block() -> None:
    global _NETWORK_BLOCKED
    _NETWORK_BLOCKED = False
    yield
    assert not _NETWORK_BLOCKED, "a test attempted a live Anthropic HTTP call"