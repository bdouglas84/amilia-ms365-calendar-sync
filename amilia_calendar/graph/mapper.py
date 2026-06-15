"""Map an Amilia Reservation to a Microsoft Graph calendar event dict."""

from amilia_calendar.amilia.models import Reservation
from amilia_calendar.sync.keys import normalize_to_utc


def _subject(reservation: Reservation) -> str:
    """Build a descriptive subject line, truncated to Graph's 255-char limit."""
    if reservation.Title:
        subject = reservation.Title
    else:
        parts = []
        if reservation.BookingType and reservation.BookingType.Name:
            parts.append(reservation.BookingType.Name)
        if reservation.Location and reservation.Location.Name:
            parts.append(reservation.Location.Name)
        subject = " — ".join(parts) if parts else "Facility Reservation"

    return subject[:255]


def _body(reservation: Reservation, composite_key: str) -> str:
    """Build an HTML event body with booking details for staff reference."""
    lines = []

    if reservation.BookingType and reservation.BookingType.Name:
        lines.append(f"<b>Booking Type:</b> {reservation.BookingType.Name}")

    if reservation.Client:
        name = reservation.Client.display_name
        if name:
            lines.append(f"<b>Client:</b> {name}")
        if reservation.Client.Email:
            lines.append(f"<b>Email:</b> {reservation.Client.Email}")

    if reservation.Contract:
        if reservation.Contract.ContractNumber:
            lines.append(f"<b>Contract #:</b> {reservation.Contract.ContractNumber}")

    lines.append(f"<b>Type:</b> {reservation.Type}")
    lines.append(f"<b>Sync Key:</b> {composite_key}")

    return "<br>".join(lines)


def _location_display(reservation: Reservation) -> str | None:
    if not reservation.Location:
        return None
    addr = reservation.Location.Address
    addr_str = addr.Address1 if addr and addr.Address1 else None
    parts = [p for p in (reservation.Location.Name, addr_str) if p]
    return ", ".join(parts) if parts else None


def reservation_to_event(
    reservation: Reservation,
    composite_key: str,
    fallback_tz: str = "America/New_York",
) -> dict:
    """Convert an Amilia Reservation to a Graph event request body.

    Timestamps are always sent as UTC to Graph. Graph displays them in the
    mailbox calendar's configured timezone (set on the Exchange mailbox).
    """
    start_utc = normalize_to_utc(reservation.Start, fallback_tz)
    end_utc = normalize_to_utc(reservation.End, fallback_tz)

    event: dict = {
        "subject": _subject(reservation),
        "body": {
            "contentType": "html",
            "content": _body(reservation, composite_key),
        },
        "start": {
            "dateTime": start_utc.strftime("%Y-%m-%dT%H:%M:%S"),
            "timeZone": "UTC",
        },
        "end": {
            "dateTime": end_utc.strftime("%Y-%m-%dT%H:%M:%S"),
            "timeZone": "UTC",
        },
        "isAllDay": reservation.AllDay,
    }

    location = _location_display(reservation)
    if location:
        event["location"] = {"displayName": location}

    return event
