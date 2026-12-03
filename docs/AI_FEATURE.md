# AI listing extraction & natural-language criteria

## Exploration summary (Dec 2025)

### Stack & layout

- **Language:** Python 3.11+ (pytest CI on 3.11).
- **App model:** Local agent (`scripts/agent.py`) runs a background **watcher** + FastAPI **web dashboard**.
- **Scrapers** (`scrapers/*.py`): fetch search-result HTML via `scrapers/http.py`, parse into a minimal `Listing` dataclass (`scrapers/listing.py`: source, id, url, title, price, address fields, coords).
- **Storage:** SQLite in `~/.easyhouse/` (`db/db.py`) with canonical dedup across platforms.
- **Filtering today:** City + radius via geocoding (`config/search_service.py`); notifications only for in-radius listings.
- **Notifications:** `services/scrape_runner.py` → `notify.notify_new_listings` → `notify/email.py` (local SMTP or Cloudflare Worker `remote_notify`).
- **Config:** `config/search.json`, `config/sources.json`; env via `config/env.load_dotenv` (loaded in agent entrypoint).
- **Tests:** `pytest` with isolated `~/.easyhouse` tmp dir (`tests/conftest.py` mocks geocoding).
- **CI:** `.github/workflows/test.yml` — `pip install -r requirements.txt` + `pytest`.

Scrapers intentionally stay dumb; **AI lives under `ai/`** and is invoked from the notification pipeline only.

## Design assumptions

| Topic | Choice |
|--------|--------|
| Validation | **Pydantic v2** (already pulled in by FastAPI) |
| Default LLM | **Anthropic Messages API** via `httpx` (no extra SDK) |
| API key env | `EASYHOUSE_ANTHROPIC_API_KEY` (also accepts `ANTHROPIC_API_KEY`) |
| Model env | `EASYHOUSE_LLM_MODEL` (default: `claude-haiku-4-5-20251001`, pinned Haiku 4.5) |
| Timeouts | `EASYHOUSE_LLM_TIMEOUT_SEC` (default 30), max output tokens configurable |
| No API key | Existing behavior: radius filter + plain email; no LLM calls |
| Raw text | Prefer detail-page HTML → plain text (`ai/detail_text.py`); fallback to title/price/city snippet |
| Cache | SQLite table `ai_extraction_cache` keyed by `source:external_id` + content hash |
| Criteria | Optional `nl_criteria` in `search.json`; parsed to `ai_filters` JSON (re-parsed when text changes) |
| Notify filter | When `ai_filters` present and extraction succeeds, **only matched** listings are emailed; others logged. If extraction fails, listing is **still emailed** with `Could not verify against your criteria`. |
| Untrusted input | Listing body wrapped in `<<<LISTING_DATA>>>` delimiters; system prompt forbids following in-listing instructions |

## Architecture

```
scrape_runner → notify_new_listings
                    → ai/notify_pipeline.py (extract, match, filter)
                    → notify/email.py (includes why_match + red flags + fields)
```

## Module map

- `ai/schemas.py` — `ExtractedListing`, `ListingFilters`, LLM response envelopes
- `ai/config.py` — env, enablement, model settings
- `ai/client.py` — `LLMClient` protocol, `AnthropicClient`, `MockLLMClient`
- `ai/prompts.py` — extraction & criteria prompts
- `ai/llm_json.py` — JSON parse, validate, retry (max 2), metrics logging
- `ai/extraction.py` — cached extraction orchestration
- `ai/criteria.py` — NL → filters
- `ai/matching.py` — deterministic filter match + one-line “why”
- `ai/cache.py` — SQLite cache helpers
- `ai/detail_text.py` — fetch/strip listing page (errors → fallback text)
- `ai/notify_pipeline.py` — batch enrich for notifications

## Eval & tests

- Offline unit tests mock `LLMClient` (see `tests/test_ai_*.py`).
- `evals/` — 25+ labeled samples (mix of Dutch/English; see `evals/README.md` for synthetic vs fixture-based).
- `scripts/run_ai_eval.py` — live eval when API key present; skips cleanly otherwise.

## Improvement log

- **2025-12-03:** Initial implementation shipped. Live eval skipped (no `EASYHOUSE_ANTHROPIC_API_KEY` in environment). Synthetic eval set: 26 cases in `evals/listings.json`. Re-run `scripts/run_ai_eval.py` locally to benchmark; up to three prompt iterations are recommended when a key is available.