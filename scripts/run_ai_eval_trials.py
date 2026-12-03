#!/usr/bin/env python3
"""Run extraction eval repeatedly; report mean and min–max (temperature 0 via client)."""

from __future__ import annotations

import argparse
import os
import statistics
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVAL_SCRIPT = ROOT / "scripts" / "run_ai_eval.py"


def _run_once(prompt: str, trial: int) -> str:
    env = {**os.environ, "EASYHOUSE_EVAL_CLEAR_CACHE": "1"}
    proc = subprocess.run(
        [
            sys.executable,
            str(EVAL_SCRIPT),
            "--dataset",
            "synthetic",
            "--prompt",
            prompt,
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    out = proc.stdout + proc.stderr
    if proc.returncode not in (0, 1, 2):
        print(out, file=sys.stderr)
        raise SystemExit(proc.returncode)
    print(f"\n### {prompt} trial {trial + 1} (exit {proc.returncode})\n")
    print(proc.stdout)
    return proc.stdout


def _parse_overall(text: str) -> float | None:
    for line in text.splitlines():
        if line.startswith("Overall field accuracy:"):
            pct = line.split(":")[1].strip().split("%")[0]
            return float(pct)
    return None


def _parse_field_lines(text: str) -> dict[str, tuple[float, int]]:
    out: dict[str, tuple[float, int]] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("rent_eur") and ": " in line and " n=" in line:
            field = line.split(":")[0].strip()
            if field not in {
                "rent_eur",
                "deposit_eur",
                "bedrooms",
                "surface_m2",
                "furnished",
                "pets_allowed",
                "available_date",
                "minimum_income_eur",
                "address",
                "neighbourhood",
                "red_flags",
            }:
                continue
        if ": " not in line or " n=" not in line:
            continue
        field = line.split(":")[0].strip()
        if field not in {
            "rent_eur",
            "deposit_eur",
            "bedrooms",
            "surface_m2",
            "furnished",
            "pets_allowed",
            "available_date",
            "minimum_income_eur",
            "address",
            "neighbourhood",
            "red_flags",
        }:
            continue
        pct = float(line.split("%")[0].split()[-1])
        n = int(line.split("n=")[1].split()[0])
        out[field] = (pct, n)
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--prompt", choices=("v0", "current", "both"), default="both")
    parser.add_argument("--trials", type=int, default=3)
    args = parser.parse_args()

    prompts = ["v0", "current"] if args.prompt == "both" else [args.prompt]
    overall_by_prompt: dict[str, list[float]] = defaultdict(list)
    field_by_prompt: dict[str, dict[str, list[float]]] = defaultdict(
        lambda: defaultdict(list)
    )

    for prompt in prompts:
        for trial in range(args.trials):
            text = _run_once(prompt, trial)
            overall = _parse_overall(text)
            if overall is not None:
                overall_by_prompt[prompt].append(overall)
            for field, (pct, _n) in _parse_field_lines(text).items():
                field_by_prompt[prompt][field].append(pct)

    print("\n========== TRIAL SUMMARY ==========")
    for prompt in prompts:
        ovs = overall_by_prompt[prompt]
        if not ovs:
            continue
        print(
            f"{prompt} overall %: mean={statistics.mean(ovs):.1f} "
            f"min={min(ovs):.1f} max={max(ovs):.1f} (n_trials={len(ovs)})"
        )
        for field in sorted(field_by_prompt[prompt]):
            vals = field_by_prompt[prompt][field]
            if not vals:
                continue
            print(
                f"  {field}: mean={statistics.mean(vals):.1f}% "
                f"min={min(vals):.1f} max={max(vals):.1f}"
            )

    if len(prompts) == 2:
        v0 = overall_by_prompt.get("v0", [])
        cur = overall_by_prompt.get("current", [])
        if v0 and cur:
            delta = statistics.mean(cur) - statistics.mean(v0)
            spread = max(
                statistics.pstdev(v0) if len(v0) > 1 else 0,
                statistics.pstdev(cur) if len(cur) > 1 else 0,
            )
            print(
                f"\nTuned vs v0 mean delta: {delta:+.1f} pp; "
                f"approx run noise (max stdev): {spread:.1f} pp"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())