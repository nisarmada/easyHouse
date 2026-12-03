# Extraction eval scoring

## Comparable fields

Every `ExtractedListing` field in `ai/eval_scoring.EVALS_SCORED_FIELDS` may be scored.

A field is **comparable** for one case when **either** side has a value (see `field_comparable`):

| Field | Comparable when |
|-------|-----------------|
| Scalar fields (`rent_eur`, `deposit_eur`, `bedrooms`, …) | Expected label is not `null` **or** model output is not `null` |
| `red_flags` | Expected list is non-empty **or** model output list is non-empty |

## Not scored (null-vs-null)

If expected is `null` (or `[]` for `red_flags`) **and** model output is also `null` / empty list, the field is **skipped** for that case. It does not affect overall accuracy.

## Spurious extra values

If expected is `null` but the model outputs a value, the case **is comparable** and counts as a **mismatch** (`field_match` uses strict equality). Example: expected `red_flags: []` but model returns `["requires 3x income"]` → one comparable point, incorrect.

## red_flags

Gold labels in `evals/listings.json` remain **legacy English strings** (unchanged). Scoring maps each string to a `(category, note)` pair via `ai/red_flags.EVAL_LEGACY_RED_FLAG`. Match when:

1. Category sets are equal, and  
2. For each gold entry with a non-null mapped `note`, some model flag with that category has a `note` containing the gold note (case-insensitive substring).  
3. Exact `(category, note)` tuple match also passes.

Spurious flags when gold is `[]` still score as comparable (see above).

## Reporting

`scripts/run_ai_eval.py` prints per-field accuracy as `pct (correct/total)`. Fields with **n < 5** comparable cases are marked **too few to judge** in the report.