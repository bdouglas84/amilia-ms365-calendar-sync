"""Content hashing for change detection.

Produces a deterministic SHA-256 hash of the fields that, if changed,
should trigger an update to the Graph calendar event.

Fields included: Start, End, Title, Location.Name, Location.Address,
BookingType.Name, IsCancelled.

Fields intentionally excluded: ReservationId (frequently null),
administrative metadata that doesn't affect the calendar display.
"""

import hashlib
import json

from amilia_calendar.amilia.models import Reservation


def _content_fields(reservation: Reservation) -> dict:
    """Extract the subset of fields used for change detection."""
    return {
        "Start": reservation.Start,
        "End": reservation.End,
        "Title": reservation.Title,
        "IsCancelled": reservation.IsCancelled,
        "AllDay": reservation.AllDay,
        "Location.Name": reservation.Location.Name if reservation.Location else None,
        "Location.Address": reservation.Location.Address if reservation.Location else None,
        "BookingType.Name": reservation.BookingType.Name if reservation.BookingType else None,
    }


def content_hash(reservation: Reservation) -> str:
    """Return a hex SHA-256 hash of the reservation's display-relevant fields."""
    fields = _content_fields(reservation)
    # json.dumps with sort_keys ensures deterministic ordering
    serialized = json.dumps(fields, sort_keys=True, default=str)
    return hashlib.sha256(serialized.encode()).hexdigest()
