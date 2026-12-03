from __future__ import annotations

import json
import logging
import re
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from ai.client import LLMClient, LLMResponse
from ai.schemas import LLMUsage

logger = logging.getLogger("easyhouse.ai")

T = TypeVar("T", bound=BaseModel)

_JSON_BLOCK = re.compile(r"\{[\s\S]*\}")


def _parse_json_object(text: str) -> dict:
    text = text.strip()
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass
    match = _JSON_BLOCK.search(text)
    if not match:
        raise ValueError("No JSON object in LLM response")
    data = json.loads(match.group(0))
    if not isinstance(data, dict):
        raise ValueError("LLM JSON must be an object")
    return data


def call_with_validation(
    client: LLMClient,
    *,
    system: str,
    user: str,
    model: type[T],
    max_retries: int = 2,
) -> tuple[T | None, LLMUsage]:
    """Call LLM, validate against Pydantic model, retry with validation errors."""
    last_error: str | None = None
    usage = LLMUsage()
    prompt = user

    for attempt in range(max_retries + 1):
        try:
            response: LLMResponse = client.complete(system=system, user=prompt)
            usage.input_tokens += response.input_tokens
            usage.output_tokens += response.output_tokens
            usage.latency_ms += response.latency_ms
            data = _parse_json_object(response.text)
            return model.model_validate(data), usage
        except (ValidationError, ValueError, json.JSONDecodeError) as exc:
            last_error = str(exc)
            logger.warning("LLM validation failed (attempt %s): %s", attempt + 1, last_error)
            if attempt >= max_retries:
                break
            prompt = (
                f"{user}\n\n"
                f"Your previous response was invalid: {last_error}\n"
                "Reply with corrected JSON only."
            )
        except TimeoutError as exc:
            logger.error("LLM timeout: %s", exc)
            return None, usage
        except httpx.HTTPStatusError as exc:
            from ai.http_errors import log_llm_http_error

            cfg = getattr(client, "_config", None)
            model_name = getattr(cfg, "model", "") if cfg is not None else ""
            log_llm_http_error(exc, model=str(model_name))
            return None, usage
        except Exception as exc:
            logger.error("LLM call failed: %s", exc)
            return None, usage

    logger.error("LLM failed after retries: %s", last_error)
    return None, usage