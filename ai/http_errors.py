from __future__ import annotations

import logging

import httpx

logger = logging.getLogger("easyhouse.ai")


def log_anthropic_http_error(*, status: int, body: str, model: str) -> None:
    lower = body.lower()
    if status == 400 and "credit balance" in lower:
        logger.error(
            "Anthropic billing: add credits — Messages API rejected (HTTP 400, model=%s)",
            model,
        )
        return
    if status == 401:
        logger.error("Anthropic API authentication failed (401, model=%s)", model)
        return
    if status == 429:
        logger.error("Anthropic API rate limited (429, model=%s)", model)
        return
    if status == 529:
        logger.error("Anthropic API overloaded (529, model=%s)", model)
        return
    logger.error(
        "Anthropic API HTTP error (model=%s, status=%s): %s",
        model,
        status,
        body,
    )


def log_llm_http_error(exc: httpx.HTTPStatusError, *, model: str = "") -> None:
    log_anthropic_http_error(
        status=exc.response.status_code,
        body=exc.response.text,
        model=model or "?",
    )