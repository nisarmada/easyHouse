#!/usr/bin/env python3
"""Run extraction accuracy evals against synthetic and held-out real listings."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config.env import load_dotenv

load_dotenv(ROOT / ".env")

from ai.client import build_client
from ai.config import load_ai_config
from ai.eval_scoring import (
    EVALS_SCORED_FIELDS,
    FIELD_LABELS,
    MIN_JUDGEMENT_N,
    field_comparable,
    field_match,
)
from ai.extraction import extract_listing
from db.db import get_connection, init_db

SYNTHETIC_PATH = ROOT / "evals" / "listings.json"
REAL_PATH = ROOT / "evals" / "real" / "listings.json"
PROMPT_V0_PATH = ROOT / "evals" / "prompts" / "extraction_system_v0.txt"

HAIKU_INPUT_PER_M = 0.25
HAIKU_OUTPUT_PER_M = 1.25


def _load_cases(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def _clear_ai_cache(conn) -> None:
    from ai.cache import ensure_cache_table

    ensure_cache_table(conn)
    conn.execute("DELETE FROM ai_extraction_cache")
    conn.commit()


def _expected_label_count(cases: list[dict], field: str) -> int:
    count = 0
    for case in cases:
        exp = case["expected"].get(field)
        if field == "red_flags":
            if exp:
                count += 1
        elif exp is not None:
            count += 1
    return count


def _print_field_coverage(cases: list[dict]) -> None:
    print("Scored schema fields (all ExtractedListing fields when comparable):")
    for name in EVALS_SCORED_FIELDS:
        label = FIELD_LABELS.get(name, name)
        n_exp = _expected_label_count(cases, name)
        print(f"  - {name} ({label}): {n_exp}/{len(cases)} with gold labels")


def _run_dataset(
    *,
    label: str,
    path: Path,
    cases: list[dict],
    client,
    config,
    conn,
) -> dict:
    if not cases:
        print(f"\n=== {label} ===\n(no cases in {path})")
        return {
            "label": label,
            "cases": 0,
            "overall_pct": None,
            "comparable": 0,
            "correct": 0,
            "invalid_rate": 0.0,
            "avg_latency": 0.0,
            "cost": 0.0,
            "failures": [],
        }

    print(f"\n=== {label} ===")
    print(f"Source: {path}")
    print(f"Cases: {len(cases)}")
    _print_field_coverage(cases)

    field_ok = {f: 0 for f in EVALS_SCORED_FIELDS}
    field_total = {f: 0 for f in EVALS_SCORED_FIELDS}
    failures: list[str] = []
    invalid = 0
    total_latency = 0.0
    total_in = 0
    total_out = 0

    for case in cases:
        case_id = case["id"]
        text = case["text"]
        expected = case["expected"]
        extracted, usage = extract_listing(
            conn,
            source=f"eval-{label}",
            external_id=case_id,
            listing_text=text,
            client=client,
            config=config,
        )
        total_latency += usage.latency_ms
        total_in += usage.input_tokens
        total_out += usage.output_tokens
        if extracted is None:
            invalid += 1
            failures.append(f"{case_id}: invalid LLM output")
            continue

        for field in EVALS_SCORED_FIELDS:
            if not field_comparable(expected, extracted, field):
                continue
            field_total[field] += 1
            if field_match(expected, extracted, field):
                field_ok[field] += 1
            else:
                failures.append(
                    f"{case_id}.{field}: expected {expected.get(field)!r} "
                    f"got {getattr(extracted, field)!r}"
                )

    comparable = sum(field_total.values())
    correct = sum(field_ok.values())
    overall = (correct / comparable * 100) if comparable else 0.0
    invalid_rate = invalid / len(cases) * 100
    avg_latency = total_latency / len(cases)
    cost = (total_in / 1_000_000 * HAIKU_INPUT_PER_M) + (
        total_out / 1_000_000 * HAIKU_OUTPUT_PER_M
    )

    print(f"Overall field accuracy: {overall:.1f}% ({correct}/{comparable})")
    print(f"Invalid output rate: {invalid_rate:.1f}% ({invalid}/{len(cases)})")
    print(f"Avg latency ms: {avg_latency:.0f}")
    print(f"Estimated cost USD: ${cost:.4f}")
    print("Per-field accuracy:")
    for field in EVALS_SCORED_FIELDS:
        total = field_total[field]
        if total == 0:
            print(f"  {field}: (no comparable cases)")
            continue
        pct = field_ok[field] / total * 100
        note = " — too few to judge" if total < MIN_JUDGEMENT_N else ""
        print(f"  {field}: {pct:.1f}% n={total} ({field_ok[field]}/{total}){note}")
    if failures:
        print("Failures:")
        for line in failures:
            print(f"  - {line}")

    return {
        "label": label,
        "cases": len(cases),
        "overall_pct": overall,
        "comparable": comparable,
        "correct": correct,
        "invalid_rate": invalid_rate,
        "avg_latency": avg_latency,
        "cost": cost,
        "failures": failures,
    }


def main() -> int:
    import os

    parser = argparse.ArgumentParser(description="Run live extraction evals.")
    parser.add_argument(
        "--dataset",
        choices=("synthetic", "real", "both"),
        default="synthetic",
        help="Which eval set to run (default: synthetic)",
    )
    parser.add_argument(
        "--prompt",
        choices=("current", "v0"),
        default="current",
        help="Extraction system prompt variant (v0 = original untuned)",
    )
    args = parser.parse_args()

    print("Scoring rules: docs/EVAL_SCORING.md")
    if args.prompt == "v0":
        import ai.prompts as prompts_module

        prompts_module.EXTRACTION_SYSTEM = PROMPT_V0_PATH.read_text(
            encoding="utf-8"
        ).strip()
        print(f"Prompt variant: v0 ({PROMPT_V0_PATH.name})")
    else:
        print("Prompt variant: current")

    if os.environ.get("EASYHOUSE_EVAL_CLEAR_CACHE", "").lower() in ("1", "true", "yes"):
        conn = get_connection()
        init_db(conn)
        _clear_ai_cache(conn)
        print("Cleared ai_extraction_cache")

    config = load_ai_config()
    print(f"Model: {config.model}")

    if not config.enabled:
        print("No EASYHOUSE_ANTHROPIC_API_KEY — skipping live eval (exit 0).")
        return 0

    client = build_client(config)
    assert client is not None

    conn = get_connection()
    init_db(conn)

    datasets: list[tuple[str, Path, list[dict]]] = []
    if args.dataset in ("synthetic", "both"):
        datasets.append(("Synthetic eval", SYNTHETIC_PATH, _load_cases(SYNTHETIC_PATH)))
    if args.dataset in ("real", "both"):
        datasets.append(("Held-out real eval", REAL_PATH, _load_cases(REAL_PATH)))

    results = [
        _run_dataset(
            label=label,
            path=path,
            cases=cases,
            client=client,
            config=config,
            conn=conn,
        )
        for label, path, cases in datasets
    ]
    conn.commit()

    worst_invalid = max((r["invalid_rate"] for r in results if r["cases"]), default=0.0)
    if worst_invalid >= 50.0:
        msg = (
            f"Eval aborted: invalid output rate {worst_invalid:.1f}% "
            "— check API billing/auth and prompts."
        )
        print(f"\nERROR: {msg}", file=sys.stderr)
        return 2 if worst_invalid >= 100.0 else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())