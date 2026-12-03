from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

RedFlagCategory = Literal[
    "income_requirement",
    "temporary_lease",
    "no_house_sharing",
    "shared_with_landlord",
    "student_only",
    "extra_utilities",
    "administration_fee",
]

RED_FLAG_CATEGORIES: tuple[RedFlagCategory, ...] = (
    "income_requirement",
    "temporary_lease",
    "no_house_sharing",
    "shared_with_landlord",
    "student_only",
    "extra_utilities",
    "administration_fee",
)

# Maps eval gold strings (unchanged labels) → (category, optional note).
EVAL_LEGACY_RED_FLAG: dict[str, tuple[RedFlagCategory, str | None]] = {
    "requires 3x income": ("income_requirement", None),
    "temporary contract 12 months": ("temporary_lease", "12 months"),
    "no house sharing": ("no_house_sharing", None),
    "shared with landlord": ("shared_with_landlord", None),
    "utilities €250 extra per month": ("extra_utilities", "€250/month"),
    "student only": ("student_only", None),
    "temporary rental max 2 years": ("temporary_lease", "max 2 years"),
    "administration fee €350 non-refundable": (
        "administration_fee",
        "€350 non-refundable",
    ),
}


class RedFlag(BaseModel):
    category: RedFlagCategory
    note: str | None = Field(default=None, max_length=80)

    @field_validator("note")
    @classmethod
    def _strip_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        text = value.strip()
        return text or None


def format_red_flag(flag: RedFlag) -> str:
    if flag.note:
        return f"{flag.category}: {flag.note}"
    return flag.category


def red_flags_to_strings(flags: list[RedFlag]) -> list[str]:
    return [format_red_flag(f) for f in flags]


def normalize_flag_set(
    flags: list[RedFlag] | None,
) -> list[tuple[RedFlagCategory, str | None]]:
    items = [(f.category, f.note) for f in (flags or [])]
    return sorted(items, key=lambda x: (x[0], x[1] or ""))


def legacy_strings_to_flag_set(strings: list[str] | None) -> list[tuple[RedFlagCategory, str | None]]:
    if not strings:
        return []
    out: list[tuple[RedFlagCategory, str | None]] = []
    for raw in strings:
        if raw not in EVAL_LEGACY_RED_FLAG:
            raise KeyError(f"unknown eval red_flag label: {raw!r}")
        out.append(EVAL_LEGACY_RED_FLAG[raw])
    return sorted(out, key=lambda x: (x[0], x[1] or ""))


# Multi-word instruction fragments that must never appear in model red_flag notes.
PROMPT_LEAK_MARKERS: tuple[str, ...] = (
    "verbatim where possible",
    "one phrase per distinct risk",
    "material risks",
    "zero or more",
    "closed category",
    "do not copy",
    "output only valid json",
    "kamer/studio type alone",
    "extra fees or utilities with amounts when stated",
)


def red_flag_contains_prompt_text(flags: list[RedFlag]) -> list[str]:
    """Return leak markers found in any category or note."""
    hits: list[str] = []
    for flag in flags:
        blob = f"{flag.category} {flag.note or ''}".lower()
        for marker in PROMPT_LEAK_MARKERS:
            if marker in blob:
                hits.append(marker)
    return hits


def validate_red_flags_no_prompt_leak(flags: list[RedFlag]) -> None:
    hits = red_flag_contains_prompt_text(flags)
    if hits:
        raise ValueError(f"red_flags contain prompt text: {hits}")