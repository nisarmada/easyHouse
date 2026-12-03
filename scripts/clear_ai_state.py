#!/usr/bin/env python3
"""Clear AI extraction cache and stale parsed criteria (no secret output)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config.env import load_dotenv
from config.paths import ensure_user_data, get_search_path

load_dotenv(ROOT / ".env")


def main() -> int:
    from ai.cache import ensure_cache_table
    from db.db import get_connection, init_db

    conn = get_connection()
    init_db(conn)
    ensure_cache_table(conn)
    deleted = conn.execute("DELETE FROM ai_extraction_cache").rowcount
    conn.commit()
    print(f"Cleared ai_extraction_cache rows: {deleted}")

    ensure_user_data()
    path = get_search_path()
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        if "ai_filters" in data or "ai_filters_criteria_hash" in data:
            data.pop("ai_filters", None)
            data.pop("ai_filters_criteria_hash", None)
            path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
            print(f"Cleared ai_filters from {path}")
        else:
            print(f"No ai_filters in {path}")
    else:
        print("No search.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())