"""Map an Amilia Reservation to a Microsoft Graph calendar event dict."""

from datetime import timedelta
from typing import Optional

from dateutil.parser import parse as parse_dt

from amilia_calendar.amilia.models import Registration, Reservation
from amilia_calendar.sync.keys import normalize_to_utc

# Graph requires Windows timezone names for all-day events.
# This app is specific to Hurricane, WV (Eastern Time).
_WINDOWS_TZ = "Eastern Standard Time"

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
    # Check Shelter before Field — some shelter locations include "Field" in the
    # full name (e.g. "Shelter 3 - Upper Baseball Fields") and would false-match.
    if "Shelter" in loc_name:
        return _CAT_SHELTER
    if "Field" in loc_name:
        return _CAT_FIELD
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
    category = _category(reservation)
    # Shelter rentals are displayed as all-day events regardless of their
    # actual time slot — a 7–10am shelter booking occupies the full day on
    # the calendar so staff see which day is blocked without reading the time.
    is_all_day = reservation.AllDay or category == _CAT_SHELTER

    event: dict = {
        "subject": _subject(reservation, registration),
        "body": {
            "contentType": "html",
            "content": _body(reservation, composite_key, registration),
        },
        "isAllDay": is_all_day,
        "showAs": "free",
        "categories": [category],
    }

    if is_all_day:
        # Graph requires midnight in a named timezone for all-day events — UTC offsets
        # are rejected. Extract the local date from Amilia's offset-aware timestamps.
        # Amilia sends end as 23:59:59 of the last day; add 1 second for exclusive end.
        # For forced all-day events (e.g. shelter rentals with intraday times), end may
        # still land on the same date as start — ensure at least start + 1 day.
        start_local = parse_dt(reservation.Start)
        end_local = parse_dt(reservation.End)
        start_date = start_local.date()
        end_date = (end_local + timedelta(seconds=1)).date()
        if end_date <= start_date:
            end_date = start_date + timedelta(days=1)
        event["start"] = {"dateTime": f"{start_date}T00:00:00", "timeZone": _WINDOWS_TZ}
        event["end"] = {"dateTime": f"{end_date}T00:00:00", "timeZone": _WINDOWS_TZ}
    else:
        start_utc = normalize_to_utc(reservation.Start, fallback_tz)
        end_utc = normalize_to_utc(reservation.End, fallback_tz)
        event["start"] = {"dateTime": start_utc.strftime("%Y-%m-%dT%H:%M:%S"), "timeZone": "UTC"}
        event["end"] = {"dateTime": end_utc.strftime("%Y-%m-%dT%H:%M:%S"), "timeZone": "UTC"}

    location = _location_display(reservation)
    if location:
        event["location"] = {"displayName": location}

    return event
