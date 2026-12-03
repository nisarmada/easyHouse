#!/usr/bin/env python3
"""Parse nl_criteria from argv or search.json and print ai_filters JSON."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config.env import load_dotenv

load_dotenv(ROOT / ".env")

from ai.criteria import load_nl_criteria, parse_criteria


def main() -> int:
    parser = argparse.ArgumentParser(description="Parse natural-language rental criteria")
    parser.add_argument("text", nargs="?", help="Criteria text (default: search.json nl_criteria)")
    args = parser.parse_args()
    text = (args.text or load_nl_criteria() or "").strip()
    if not text:
        print("No criteria text. Set nl_criteria in search.json or pass as argument.", file=sys.stderr)
        return 1
    result = parse_criteria(text, persist=True)
    if result is None:
        print("Could not parse criteria (is EASYHOUSE_ANTHROPIC_API_KEY set?)", file=sys.stderr)
        return 2
    print(json.dumps(result.filters.model_dump(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())