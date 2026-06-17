"""Tests for composite key derivation."""

import pytest

from amilia_calendar.sync.keys import derive_composite_key, normalize_to_utc
from amilia_calendar.amilia.models import Reservation


# ── normalize_to_utc ─────────────────────────────────────────────────────────

def test_normalize_utc_z_suffix():
    dt = normalize_to_utc("2026-07-04T14:00:00Z")
    assert dt.isoformat() == "2026-07-04T14:00:00+00:00"


def test_normalize_explicit_offset():
    dt = normalize_to_utc("2026-07-04T10:00:00-04:00")
    assert dt.isoformat() == "2026-07-04T14:00:00+00:00"


def test_normalize_naive_applies_fallback_tz(caplog):
    import logging
    with caplog.at_level(logging.WARNING):
        dt = normalize_to_utc("2026-07-04T10:00:00", fallback_tz="America/New_York")
    assert dt.tzinfo is not None
    assert "naive timestamp" in caplog.text


def test_normalize_invalid_raises():
    with pytest.raises(ValueError, match="Cannot parse"):
        normalize_to_utc("not-a-date")


# ── derive_composite_key ─────────────────────────────────────────────────────

def test_key_rental_contract(rental_contract):
    key = derive_composite_key(rental_contract)
    assert key == "RentalContract-4821"


def test_key_admin_booking(admin_booking):
    key = derive_composite_key(admin_booking)
    assert key == "AdminBooking-301"


def test_key_facility_booking(facility_booking):
    key = derive_composite_key(facility_booking)
    assert key == "FacilityBooking-FB-402"


def test_key_activity(activity):
    # Activity keeps start time — Activity.Id is not unique per occurrence
    key = derive_composite_key(activity)
    assert key == "Activity-555-2026-07-20T13:00:00Z"


def test_key_cancelled_contract(cancelled_contract):
    # Cancellation status doesn't affect key derivation
    key = derive_composite_key(cancelled_contract)
    assert key == "RentalContract-4822"


def test_key_client_reservation(client_reservation):
    key = derive_composite_key(client_reservation)
    assert key == "ClientReservation-701"


def test_key_unknown_type_logs_error(caplog):
    import logging
    raw = {
        "Type": "UnknownFutureType",
        "Start": "2026-07-04T10:00:00-04:00",
        "End": "2026-07-04T11:00:00-04:00",
    }
    res = Reservation.model_validate(raw)
    with caplog.at_level(logging.ERROR):
        key = derive_composite_key(res)
    assert "unknown" in key.lower()
    assert "UnknownFutureType" in caplog.text


def test_key_is_stable_across_calls(rental_contract):
    """Same reservation always produces the same key."""
    key1 = derive_composite_key(rental_contract)
    key2 = derive_composite_key(rental_contract)
    assert key1 == key2


def test_key_offset_normalization():
    """Non-Activity keys are source-ID only — offset differences are irrelevant."""
    base = {
        "Type": "AdminBooking",
        "Start": "2026-07-15T08:00:00-04:00",
        "End": "2026-07-15T09:00:00-04:00",
        "AdminBooking": {"Id": 999},
    }
    utc_variant = {**base, "Start": "2026-07-15T12:00:00Z", "End": "2026-07-15T13:00:00Z"}

    res1 = Reservation.model_validate(base)
    res2 = Reservation.model_validate(utc_variant)

    assert derive_composite_key(res1) == derive_composite_key(res2) == "AdminBooking-999"


def test_key_activity_offset_normalization():
    """Activity keys include start time — same UTC moment with different offsets must match."""
    base = {
        "Type": "Activity",
        "Start": "2026-07-20T09:00:00-04:00",
        "End": "2026-07-20T10:00:00-04:00",
        "Activity": {"Id": 555},
    }
    utc_variant = {**base, "Start": "2026-07-20T13:00:00Z", "End": "2026-07-20T14:00:00Z"}

    res1 = Reservation.model_validate(base)
    res2 = Reservation.model_validate(utc_variant)

    assert derive_composite_key(res1) == derive_composite_key(res2) == "Activity-555-2026-07-20T13:00:00Z"
