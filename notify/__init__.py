from __future__ import annotations

import smtplib

from db.db import get_connection, init_db
from scrapers.listing import Listing

from notify.email import notify_email


def notify_new_listings(
    listings: list[Listing],
    *,
    conn=None,
) -> None:
    """Send email notifications when new listings are found."""
    if not listings:
        return

    try:
        own_conn = conn is None
        if own_conn:
            conn = get_connection()
            init_db(conn)
        from ai.notify_pipeline import enrich_listings_for_notify

        enriched = enrich_listings_for_notify(conn, listings)
        if not enriched:
            return
        notify_email(enriched, conn=conn)
        if own_conn:
            conn.commit()
    except (RuntimeError, TimeoutError, OSError, smtplib.SMTPException) as exc:
        print(f"Notification warning: email: {exc}")
