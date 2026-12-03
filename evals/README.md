# AI extraction evaluation set

All samples in `listings.json` are **synthetic** (hand-written for this repo). They are **not** scraped live listings.

Do not present eval scores from this file as real-world platform accuracy — use them to compare prompts/models over time on controlled examples.

## Run

```bash
.venv/bin/python scripts/run_ai_eval.py
```

Exits 0 without an API key (skips live calls). With `EASYHOUSE_ANTHROPIC_API_KEY`, calls Anthropic and prints per-field accuracy, failures, latency, and estimated cost.