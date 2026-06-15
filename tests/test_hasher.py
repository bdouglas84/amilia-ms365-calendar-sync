"""Tests for content hashing."""

import pytest

from amilia_calendar.amilia.models import Reservation
from amilia_calendar.sync.hasher import content_hash


def _make_reservation(**overrides) -> Reservation:
    base = {
        "Type": "RentalContract",
        "Start": "2026-07-04T10:00:00-04:00",
        "End": "2026-07-04T16:00:00-04:00",
        "Title": "Test Reservation",
        "AllDay": False,
        "IsCancelled": False,
        "Location": {"Id": 1, "Name": "Pavilion", "Address": "123 Main St"},
        "BookingType": {"Id": 10, "Name": "Pavilion Rental"},
        "Contract": {"Id": 100, "ContractNumber": "RC-001"},
    }
    base.update(overrides)
    return Reservation.model_validate(base)


def test_hash_is_deterministic():
    res = _make_reservation()
    assert content_hash(res) == content_hash(res)


def test_hash_is_hex_string():
    res = _make_reservation()
    h = content_hash(res)
    assert len(h) == 64  # SHA-256 hex
    assert all(c in "0123456789abcdef" for c in h)


def test_hash_changes_on_title_change():
    res1 = _make_reservation(Title="Original Title")
    res2 = _make_reservation(Title="Updated Title")
    assert content_hash(res1) != content_hash(res2)


def test_hash_changes_on_start_change():
    res1 = _make_reservation(Start="2026-07-04T10:00:00-04:00")
    res2 = _make_reservation(Start="2026-07-04T11:00:00-04:00")
    assert content_hash(res1) != content_hash(res2)


def test_hash_changes_on_end_change():
    res1 = _make_reservation(End="2026-07-04T16:00:00-04:00")
    res2 = _make_reservation(End="2026-07-04T17:00:00-04:00")
    assert content_hash(res1) != content_hash(res2)


def test_hash_changes_on_cancellation():
    res1 = _make_reservation(IsCancelled=False)
    res2 = _make_reservation(IsCancelled=True)
    assert content_hash(res1) != content_hash(res2)


def test_hash_changes_on_location_name_change():
    res1 = _make_reservation(Location={"Id": 1, "Name": "Pavilion A", "Address": None})
    res2 = _make_reservation(Location={"Id": 1, "Name": "Pavilion B", "Address": None})
    assert content_hash(res1) != content_hash(res2)


def test_hash_stable_when_irrelevant_fields_differ():
    """Contract.ContractNumber is display info in the body, but not a hash field —
    changing it alone should NOT change the hash (body changes are cosmetic)."""
    # Both have the same display fields that drive the hash
    res1 = _make_reservation(Contract={"Id": 100, "ContractNumber": "RC-001"})
    res2 = _make_reservation(Contract={"Id": 100, "ContractNumber": "RC-002"})
    # Contract fields are not in the hash — hashes should be equal
    assert content_hash(res1) == content_hash(res2)
