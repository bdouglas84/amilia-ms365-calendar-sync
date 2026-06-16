"""Map an Amilia Reservation to a Microsoft Graph calendar event dict."""

from typing import Optional

from amilia_calendar.amilia.models import Registration, Reservation
from amilia_calendar.sync.keys import normalize_to_utc

# Category names must match the master categories created by ensure_categories().
_CAT_FIELD = "Field Rental"
_CAT_SHELTER = "Shelter Rental"
_CAT_PARTY = "Private Party"
_CAT_COMPLEX = "Complex Rental"

# FacilityBooking events from online bookings carry a generic Title — skip it.
_GENERIC_TITLES = {"Facility Booking", "Facility Reservation"}


def _category(reservation: Reservation) -> str:
    """Determine the Outlook category based on reservation type and location."""
    if reservation.Type == "Activity":
        return _CAT_PARTY
    loc_name = (reservation.Location.Name or "") if reservation.Location else ""
    if "Field" in loc_name:
        return _CAT_FIELD
    if "Shelter" in loc_name:
        return _CAT_SHELTER
    return _CAT_COMPLEX


def _subject(reservation: Reservation, registration: Optional[Registration] = None) -> str:
    """Build a descriptive subject line, truncated to Graph's 255-char limit."""
    # Activity (drop-in Private Party) — use person name from registration
    if reservation.Type == "Activity" and registration and registration.Person:
        name = registration.Person.display_name
        activity = reservation.Activity.Name if reservation.Activity else "Private Party"
        return f"{name} — {activity}"[:255]

    # Use Title unless it's a generic placeholder set by online booking system
    if reservation.Title and reservation.Title not in _GENERIC_TITLES:
        return reservation.Title[:255]

    # Build from Client name + Location (covers FacilityBooking online bookings)
    parts = []
    if reservation.Client:
        name = reservation.Client.display_name
        if name:
            parts.append(name)
    if reservation.Location and reservation.Location.Name:
        parts.append(reservation.Location.Name)
    return (" — ".join(parts) if parts else "Facility Reservation")[:255]


def _body(
    reservation: Reservation,
    composite_key: str,
    registration: Optional[Registration] = None,
) -> str:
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

    # Activity type: person data comes from the registrations endpoint (includes phone)
    if registration and registration.Person:
        person = registration.Person
        if not reservation.Client:
            if person.display_name:
                lines.append(f"<b>Client:</b> {person.display_name}")
            if person.Email:
                lines.append(f"<b>Email:</b> {person.Email}")
        if person.best_phone:
            lines.append(f"<b>Phone:</b> {person.best_phone}")

    if reservation.Contract and reservation.Contract.ContractNumber:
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
    registration: Optional[Registration] = None,
) -> dict:
    """Convert an Amilia Reservation to a Graph event request body.

    Timestamps are always sent as UTC to Graph. Graph displays them in the
    mailbox calendar's configured timezone (set on the Exchange mailbox).
    """
    start_utc = normalize_to_utc(reservation.Start, fallback_tz)
    end_utc = normalize_to_utc(reservation.End, fallback_tz)

    event: dict = {
        "subject": _subject(reservation, registration),
        "body": {
            "contentType": "html",
            "content": _body(reservation, composite_key, registration),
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
        "categories": [_category(reservation)],
    }

    location = _location_display(reservation)
    if location:
        event["location"] = {"displayName": location}

    return event
