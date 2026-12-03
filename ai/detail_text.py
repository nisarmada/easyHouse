from __future__ import annotations

import re

from bs4 import BeautifulSoup
from scrapers.listing import Listing


def listing_fallback_text(listing: Listing) -> str:
    parts = [
        f"Title: {listing.title}",
        f"URL: {listing.url}",
        f"Price (scraped): {listing.price_eur}",
        f"City: {listing.city}",
        f"Street: {listing.street}",
        f"Postcode: {listing.postcode}",
    ]
    return "\n".join(p for p in parts if p and not p.endswith(": None"))


def html_to_plain_text(html: str, *, max_chars: int = 12000) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    text = soup.get_text(separator="\n")
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()[:max_chars]


def fetch_listing_text(listing: Listing, *, fetch_detail: bool) -> str:
    if not fetch_detail:
        return listing_fallback_text(listing)
    try:
        from scrapers.http import fetch_html

        html = fetch_html(listing.url)
        plain = html_to_plain_text(html)
        if len(plain) < 80:
            return listing_fallback_text(listing) + "\n\n" + plain
        return plain
    except Exception:
        return listing_fallback_text(listing)