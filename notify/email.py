from __future__ import annotations

import smtplib
from email.message import EmailMessage

from db.db import get_connection, init_db

from notify.smtp_config import ServiceSmtpConfig, load_service_smtp_config


def send_service_email(
    *,
    to_address: str,
    subject: str,
    plain_body: str,
    html_body: str | None = None,
    config: ServiceSmtpConfig | None = None,
) -> None:
    smtp = config or load_service_smtp_config()
    if smtp is None:
        raise RuntimeError(
            "Email delivery is not configured. "
            "Add SMTP settings under Settings → Email delivery."
        )

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = smtp.from_address
    message["To"] = to_address
    message.set_content(plain_body)
    if html_body:
        message.add_alternative(html_body, subtype="html")

    with smtplib.SMTP(smtp.host, smtp.port, timeout=30) as client:
        if smtp.use_tls:
            client.starttls()
        if smtp.username and smtp.password:
            client.login(smtp.username, smtp.password)
        client.send_message(message)


def _listing_fields_plain(item) -> str:
    from ai.matching import effective_rent

    listing = getattr(item, "listing", item)
    extracted = getattr(item, "extracted", None)
    why = getattr(item, "why_match", "") or ""
    red_flags = getattr(item, "red_flags", None) or []

    price = effective_rent(extracted, listing)
    price_s = f"€{price:,}" if price else "?"
    city = f" ({listing.city})" if listing.city else ""
    lines = [f"{price_s} — {listing.title}{city}", listing.url]
    if why:
        lines.append(f"Why: {why}")
    if extracted:
        detail_bits = []
        if extracted.bedrooms is not None:
            detail_bits.append(f"{extracted.bedrooms} bed")
        if extracted.surface_m2 is not None:
            detail_bits.append(f"{extracted.surface_m2:g} m²")
        if extracted.furnished is not None:
            detail_bits.append("furnished" if extracted.furnished else "unfurnished")
        if extracted.pets_allowed is not None:
            detail_bits.append("pets OK" if extracted.pets_allowed else "no pets")
        if detail_bits:
            lines.append(" | ".join(detail_bits))
    flags = list(red_flags)
    if extracted and extracted.red_flags:
        from ai.red_flags import red_flags_to_strings

        flags = list(dict.fromkeys([*flags, *red_flags_to_strings(extracted.red_flags)]))
    if flags:
        lines.append("Red flags: " + "; ".join(flags))
    return "\n".join(lines)


def _format_listing_plain(item) -> str:
    return _listing_fields_plain(item)


def _format_listing_html(item) -> str:
    plain = _listing_fields_plain(item)
    listing = getattr(item, "listing", item)
    url = _escape_html(listing.url)
    body = _escape_html(plain).replace("\n", "<br>\n")
    return f'<p>{body}<br><a href="{url}">{url}</a></p>'


def _escape_html(value: str) -> str:
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def notify_email(listings: list, *, conn=None) -> None:
    if not listings:
        return

    from auth.local_cache import load_session_token
    from auth.remote import RemoteAuthError, remote_notify
    from auth.service import get_active_notification_email
    from config.paths import remote_auth_enabled

    if conn is None:
        conn = get_connection()
        init_db(conn)
    to_address = get_active_notification_email(conn)
    if not to_address:
        return

    if remote_auth_enabled():
        token = load_session_token()
        if not token:
            return
        payload = []
        for item in listings:
            listing = getattr(item, "listing", item)
            entry = {
                "title": listing.title,
                "price_eur": listing.price_eur,
                "city": listing.city,
                "url": listing.url,
            }
            why = getattr(item, "why_match", None)
            if why:
                entry["why_match"] = why
            extracted = getattr(item, "extracted", None)
            if extracted is not None:
                entry["extracted"] = extracted.model_dump()
            red = getattr(item, "red_flags", None) or []
            if red:
                entry["red_flags"] = red
            payload.append(entry)
        try:
            remote_notify(token, payload)
        except RemoteAuthError as exc:
            print(f"Notification warning: could not send alert email: {exc}")
        return

    config = load_service_smtp_config()
    if config is None:
        print("Notification warning: email delivery is not configured")
        return

    count = len(listings)
    subject = f"easyHouse: {count} new listing{'s' if count != 1 else ''}"
    plain_lines = [_format_listing_plain(listing) for listing in listings]
    plain_body = f"{count} new listing{'s' if count != 1 else ''}\n\n" + "\n\n".join(plain_lines)
    html_body = (
        f"<html><body><p>{count} new listing{'s' if count != 1 else ''}</p>"
        + "".join(_format_listing_html(listing) for listing in listings)
        + "</body></html>"
    )
    send_service_email(
        to_address=to_address,
        subject=subject,
        plain_body=plain_body,
        html_body=html_body,
        config=config,
    )
