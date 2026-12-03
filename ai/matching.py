from __future__ import annotations

import logging

from scrapers.listing import Listing

from ai.red_flags import format_red_flag, red_flags_to_strings
from ai.schemas import ExtractedListing, ListingFilters, MatchResult

logger = logging.getLogger("easyhouse.ai")

_METRO_HINTS = (
    "metro",
    "tram",
    "ns ",
    "station",
    "amstel",
    "zuid",
    "sloterdijk",
    "bijlmer",
)

WHY_MAX_LEN = 140


def effective_rent(extracted: ExtractedListing | None, listing: Listing) -> int | None:
    if extracted and extracted.rent_eur is not None:
        return extracted.rent_eur
    return listing.price_eur


def _text_blob(extracted: ExtractedListing | None, listing: Listing) -> str:
    parts: list[str] = [listing.title or "", listing.url or ""]
    if extracted:
        parts.extend(
            [
                extracted.address or "",
                extracted.neighbourhood or "",
                " ".join(format_red_flag(f) for f in extracted.red_flags),
            ]
        )
    return " ".join(parts).lower()


def _metro_status(blob: str) -> str:
    if any(hint in blob for hint in _METRO_HINTS):
        return "matched"
    return "unknown"


def _truncate_why(text: str, *, max_len: int = WHY_MAX_LEN) -> str:
    text = text.strip()
    if len(text) <= max_len:
        return text
    return text[: max_len - 1].rstrip() + "…"


def evaluate_listing(
    listing: Listing,
    extracted: ExtractedListing | None,
    filters: ListingFilters,
) -> tuple[bool, list[str], str, str]:
    """Return (hard_pass, soft_warnings, why_short, criteria_audit)."""
    hard_fail = False
    soft_warnings: list[str] = []
    status_parts: list[str] = []
    summary_parts: list[str] = []
    verify_gaps: list[str] = []

    rent = effective_rent(extracted, listing)
    blob = _text_blob(extracted, listing)
    beds = extracted.bedrooms if extracted else None

    if rent is not None:
        if filters.max_rent_eur is not None:
            summary_parts.append(f"€{rent:,} (max €{filters.max_rent_eur:,})")
        elif filters.min_rent_eur is not None:
            summary_parts.append(f"€{rent:,} (min €{filters.min_rent_eur:,})")
        else:
            summary_parts.append(f"€{rent:,}")

    if filters.max_rent_eur is not None:
        if rent is None:
            status_parts.append("max rent: unknown")
            verify_gaps.append("max rent")
        elif rent > filters.max_rent_eur:
            status_parts.append(
                f"max rent: mismatch (€{rent:,} > €{filters.max_rent_eur:,})"
            )
            hard_fail = True
        else:
            status_parts.append("max rent: matched")

    if filters.min_rent_eur is not None:
        if rent is None:
            status_parts.append("min rent: unknown")
            verify_gaps.append("min rent")
        elif rent < filters.min_rent_eur:
            status_parts.append(
                f"min rent: mismatch (€{rent:,} < €{filters.min_rent_eur:,})"
            )
            hard_fail = True
        else:
            status_parts.append("min rent: matched")

    if beds is not None and filters.min_bedrooms is not None:
        summary_parts.append(f"{beds} bed" + ("s" if beds != 1 else ""))

    if filters.min_bedrooms is not None:
        if beds is None:
            status_parts.append("min bedrooms: unknown")
            verify_gaps.append("min bedrooms")
        elif beds < filters.min_bedrooms:
            status_parts.append(
                f"min bedrooms: mismatch ({beds} < {filters.min_bedrooms})"
            )
            hard_fail = True
        else:
            status_parts.append("min bedrooms: matched")

    if filters.max_bedrooms is not None:
        if beds is None:
            status_parts.append("max bedrooms: unknown")
            verify_gaps.append("max bedrooms")
        elif beds > filters.max_bedrooms:
            status_parts.append(
                f"max bedrooms: mismatch ({beds} > {filters.max_bedrooms})"
            )
            hard_fail = True
        else:
            status_parts.append("max bedrooms: matched")

    if filters.min_surface_m2 is not None:
        surface = extracted.surface_m2 if extracted else None
        if surface is None:
            status_parts.append("min surface: unknown")
            verify_gaps.append("min surface")
        elif surface < filters.min_surface_m2:
            status_parts.append(
                f"min surface: mismatch ({surface} m² < {filters.min_surface_m2:g} m²)"
            )
            hard_fail = True
        else:
            status_parts.append("min surface: matched")

    if filters.furnished is True:
        if extracted is None or extracted.furnished is None:
            status_parts.append("furnished: unknown")
            verify_gaps.append("furnished")
        elif extracted.furnished is False:
            status_parts.append("furnished: mismatch (unfurnished)")
            hard_fail = True
        else:
            status_parts.append("furnished: matched")

    if filters.pets_allowed is True:
        if extracted is None or extracted.pets_allowed is None:
            status_parts.append("pets OK: unknown")
            summary_parts.append("pets unknown (you asked for pets OK)")
            soft_warnings.append("pets unknown")
        elif extracted.pets_allowed is False:
            status_parts.append("pets OK: mismatch (listing does not allow pets)")
            summary_parts.append("no pets (you asked for pets OK)")
            soft_warnings.append("pets mismatch")
        else:
            status_parts.append("pets OK: matched")
            summary_parts.append("pets OK")

    if filters.neighbourhood_keywords:
        hit = any(kw.lower() in blob for kw in filters.neighbourhood_keywords)
        areas = ", ".join(filters.neighbourhood_keywords)
        if hit:
            status_parts.append(f"area ({areas}): matched")
        else:
            status_parts.append(f"area ({areas}): mismatch (not mentioned)")
            hard_fail = True

    if filters.near_metro is True:
        if _metro_status(blob) == "matched":
            status_parts.append("near metro: matched")
            summary_parts.append("near metro")
        else:
            status_parts.append("near metro: unknown")
            summary_parts.append("metro unknown")
            soft_warnings.append("near metro unknown")

    for gap in verify_gaps:
        summary_parts.append(f"could not verify {gap}")

    why_body = ", ".join(summary_parts) if summary_parts else "Within your search area"
    why_short = _truncate_why(why_body)
    audit = "Criteria: " + "; ".join(status_parts) if status_parts else why_body
    return (
        not hard_fail and bool(status_parts or summary_parts),
        soft_warnings,
        why_short,
        audit,
    )


def match_listing(
    listing: Listing,
    extracted: ExtractedListing | None,
    filters: ListingFilters | None,
) -> MatchResult:
    red_flags = red_flags_to_strings(extracted.red_flags) if extracted else []

    if filters is None:
        return MatchResult(
            matched=True,
            why_match="Within your search area",
            red_flags=red_flags,
        )

    hard_pass, soft_warnings, why_short, audit = evaluate_listing(
        listing, extracted, filters
    )
    logger.info("Match audit %s %s: %s", listing.source, listing.external_id, audit)
    return MatchResult(
        matched=hard_pass,
        why_match=why_short,
        soft_warnings=soft_warnings,
        red_flags=red_flags,
    )