"""Composite key derivation for Amilia reservations.

The composite key is the idempotency anchor for the entire sync. It must be:
  - Stable: the same reservation always produces the same key
  - Unique: no two distinct reservations produce the same key
  - Derived from normalized UTC timestamps to avoid key drift from offset changes

Format: "{Type}-{source_id}"                   (FacilityBooking only — ReservationId is per-slot)
        "{Type}-{source_id}-{start_utc_iso}"  (all other types — booking ID is shared across slots)

IMPORTANT: Several sub-object field names are assumptions that must be verified
against real API responses before the first production run. Look for TODO comments.
"""

import logging
from datetime import datetime, timezone, timedelta

from amilia_calendar.amilia.models import Reservation

logger = logging.getLogger(__name__)


def normalize_to_utc(iso_str: str, fallback_tz: str = "America/New_York") -> datetime:
    """Parse an ISO 8601 datetime string and return a UTC-aware datetime.

    Handles:
    - UTC with Z suffix:    "2026-06-15T13:00:00Z"
    - Explicit offset:      "2026-06-15T08:00:00-05:00"
    - Naive (no tz info):   "2026-06-15T08:00:00" — treated as fallback_tz

    The fallback_tz path requires the `zoneinfo` stdlib module (Python 3.9+).
    Verify actual Amilia timestamp format from real data before relying on this.
    """
    # Normalize Z suffix
    cleaned = iso_str.replace("Z", "+00:00")

    try:
        dt = datetime.fromisoformat(cleaned)
    except ValueError as exc:
        raise ValueError(f"Cannot parse Amilia timestamp: {iso_str!r}") from exc

    if dt.tzinfo is None:
        # Naive timestamp — apply fallback timezone
        from zoneinfo import ZoneInfo
        logger.warning(
            "Amilia returned a naive timestamp: %r. Assuming %s. "
            "Verify EVENT_TIMEZONE in .env matches the actual Amilia org timezone.",
            iso_str,
            fallback_tz,
        )
        dt = dt.replace(tzinfo=ZoneInfo(fallback_tz))

    return dt.astimezone(timezone.utc)


def _source_id_for(reservation: Reservation) -> str:
    """Extract the type-specific stable ID from a reservation."""
    rtype = reservation.Type

    if rtype == "RentalContract":
        if reservation.Contract and reservation.Contract.Id is not None:
            return str(reservation.Contract.Id)
        logger.warning("RentalContract has no Contract.Id: %r", reservation.model_dump())
        return "nocontractid"

    if rtype == "AdminBooking":
        if reservation.AdminBooking and reservation.AdminBooking.Id is not None:
            return str(reservation.AdminBooking.Id)
        logger.warning("AdminBooking has no AdminBooking.Id: %r", reservation.model_dump())
        return "noadminbookingid"

    if rtype == "FacilityBooking":
        # Real API data shows AdminBooking is always null for FacilityBooking.
        # Use the top-level ReservationId (e.g. "FB-2478148") which is always present and unique.
        if reservation.ReservationId is not None:
            return str(reservation.ReservationId)
        logger.warning("FacilityBooking has no ReservationId: %r", reservation.model_dump())
        return "nofacilitybookingid"

    if rtype == "ClientReservation":
        # TODO: verify ClientReservation sub-object ID field name from real data.
        if reservation.ClientReservation and reservation.ClientReservation.Id is not None:
            return str(reservation.ClientReservation.Id)
        logger.warning("ClientReservation has no ClientReservation.Id: %r", reservation.model_dump())
        return "noclientreservationid"

    if rtype == "Activity":
        # Activities recur — Activity.Id alone is not unique per occurrence.
        # We combine with Start (UTC) to get a unique key per occurrence.
        if reservation.Activity and reservation.Activity.Id is not None:
            return str(reservation.Activity.Id)
        logger.warning("Activity has no Activity.Id: %r", reservation.model_dump())
        return "noactivityid"

    # Unknown type — use a fallback so we don't crash, but flag it clearly.
    logger.error(
        "Unknown reservation Type %r — cannot derive stable key. "
        "This type needs to be added to keys.py.",
        rtype,
    )
    return "unknown"


def derive_composite_key(reservation: Reservation, fallback_tz: str = "America/New_York") -> str:
    """Return a stable, unique composite key for a reservation.

    FacilityBooking uses the top-level ReservationId (e.g. "FB-2478148") which
    is unique per time slot, so start time is omitted — a rescheduled slot
    produces the same key and is updated in place.

    All other types (Activity, AdminBooking, ClientReservation, RentalContract)
    use a booking-level ID that is shared across every time slot in a
    multi-occurrence booking. Start time is included to make each slot unique.
    """
    source_id = _source_id_for(reservation)
    if reservation.Type == "FacilityBooking":
        return f"{reservation.Type}-{source_id}"
    start_utc = normalize_to_utc(reservation.Start, fallback_tz)
    start_str = start_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    return f"{reservation.Type}-{source_id}-{start_str}"
