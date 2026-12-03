from __future__ import annotations

from datetime import date
from typing import Any

from pydantic import BaseModel, Field, field_validator

from ai.red_flags import RedFlag, validate_red_flags_no_prompt_leak


class ExtractedListing(BaseModel):
    """Structured fields extracted from listing text — unknowns are null."""

    rent_eur: int | None = None
    deposit_eur: int | None = None
    bedrooms: int | None = None
    surface_m2: float | None = None
    furnished: bool | None = None
    pets_allowed: bool | None = None
    available_date: str | None = None
    minimum_income_eur: int | None = None
    address: str | None = None
    neighbourhood: str | None = Field(
        default=None,
        description=(
            "District or neighbourhood name from the listing — not the city alone "
            "when a district is named."
        ),
    )
    red_flags: list[RedFlag] = Field(default_factory=list)

    @field_validator("available_date")
    @classmethod
    def _iso_date_or_null(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        try:
            date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError("available_date must be YYYY-MM-DD or null") from exc
        return value

    @field_validator("red_flags")
    @classmethod
    def _validate_red_flags(cls, value: list[Any]) -> list[RedFlag]:
        flags = [RedFlag.model_validate(item) if not isinstance(item, RedFlag) else item for item in value]
        validate_red_flags_no_prompt_leak(flags)
        return flags


class ListingFilters(BaseModel):
    """Structured filters parsed from natural-language criteria."""

    max_rent_eur: int | None = None
    min_rent_eur: int | None = None
    min_bedrooms: int | None = None
    max_bedrooms: int | None = None
    min_surface_m2: float | None = None
    furnished: bool | None = None
    pets_allowed: bool | None = None
    near_metro: bool | None = None
    neighbourhood_keywords: list[str] = Field(default_factory=list)
    notes: str | None = None


class MatchResult(BaseModel):
    matched: bool
    why_match: str
    soft_warnings: list[str] = Field(default_factory=list)
    red_flags: list[str] = Field(default_factory=list)


class LLMUsage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: float = 0.0


class CriteriaParseResult(BaseModel):
    filters: ListingFilters
    usage: LLMUsage = Field(default_factory=LLMUsage)