"""Tests for the three-way diff logic."""

import pytest

from amilia_calendar.amilia.models import Reservation
from amilia_calendar.sync.differ import compute_diff
from amilia_calendar.sync.hasher import content_hash
from amilia_calendar.sync.keys import derive_composite_key


def _make_item(
    contract_id: int,
    start: str = "2026-07-04T10:00:00-04:00",
    title: str = "Test",
    is_cancelled: bool = False,
) -> tuple:
    """Create a (Reservation, composite_key, content_hash) tuple for test use."""
    raw = {
        "Type": "RentalContract",
        "Title": title,
        "Start": start,
        "End": "2026-07-04T12:00:00-04:00",
        "AllDay": False,
        "IsCancelled": is_cancelled,
        "Location": {"Id": 1, "Name": "Pavilion", "Address": None},
        "BookingType": {"Id": 10, "Name": "Rental", "Color": None},
        "Contract": {"Id": contract_id, "ContractNumber": f"RC-{contract_id}"},
    }
    res = Reservation.model_validate(raw)
    key = derive_composite_key(res)
    c_hash = content_hash(res)
    return res, key, c_hash


# ── New reservation (not in DB) ───────────────────────────────────────────────

def test_new_active_reservation_is_created():
    item = _make_item(1)
    diff = compute_diff([item], db_state={})
    assert len(diff.to_create) == 1
    assert diff.to_create[0].Contract.Id == 1


def test_new_cancelled_reservation_is_skipped():
    """If a reservation is already cancelled and we've never seen it, do nothing."""
    item = _make_item(2, is_cancelled=True)
    diff = compute_diff([item], db_state={})
    assert diff.to_create == []
    assert diff.to_update == []
    assert diff.to_delete == []


# ── Existing reservation, no change ──────────────────────────────────────────

def test_unchanged_reservation_is_skipped():
    res, key, c_hash = _make_item(3)
    db_state = {key: {"graph_event_id": "gid-abc", "content_hash": c_hash, "is_deleted_in_graph": 0}}
    diff = compute_diff([(res, key, c_hash)], db_state)
    assert diff.to_create == []
    assert diff.to_update == []
    assert diff.to_delete == []
    assert diff.unchanged_count == 1


# ── Existing reservation, content changed ────────────────────────────────────

def test_changed_reservation_is_updated():
    res, key, c_hash = _make_item(4, title="Original Title")
    old_hash = "old_hash_value_that_differs"
    db_state = {key: {"graph_event_id": "gid-xyz", "content_hash": old_hash, "is_deleted_in_graph": 0}}
    diff = compute_diff([(res, key, c_hash)], db_state)
    assert len(diff.to_update) == 1
    assert diff.to_update[0][1] == "gid-xyz"


def test_changed_reservation_without_graph_id_is_recreated():
    """If graph_event_id is null in DB (create failed previously), treat as new."""
    res, key, c_hash = _make_item(5, title="Some Title")
    old_hash = "stale_hash"
    db_state = {key: {"graph_event_id": None, "content_hash": old_hash, "is_deleted_in_graph": 0}}
    diff = compute_diff([(res, key, c_hash)], db_state)
    assert len(diff.to_create) == 1


# ── Cancellation ─────────────────────────────────────────────────────────────

def test_cancelled_existing_reservation_is_deleted():
    res, key, c_hash = _make_item(6, is_cancelled=True)
    db_state = {key: {"graph_event_id": "gid-del", "content_hash": c_hash, "is_deleted_in_graph": 0}}
    diff = compute_diff([(res, key, c_hash)], db_state)
    assert len(diff.to_delete) == 1
    assert diff.to_delete[0] == (key, "gid-del")


def test_already_deleted_cancellation_is_ignored():
    """If is_deleted_in_graph=1, skip — we already handled this cancellation."""
    res, key, c_hash = _make_item(7, is_cancelled=True)
    db_state = {key: {"graph_event_id": "gid-gone", "content_hash": c_hash, "is_deleted_in_graph": 1}}
    diff = compute_diff([(res, key, c_hash)], db_state)
    assert diff.to_delete == []


def test_cancelled_without_graph_id_is_ignored():
    """Cancelled reservation that was never successfully pushed to Graph — nothing to delete."""
    res, key, c_hash = _make_item(8, is_cancelled=True)
    db_state = {key: {"graph_event_id": None, "content_hash": c_hash, "is_deleted_in_graph": 0}}
    diff = compute_diff([(res, key, c_hash)], db_state)
    assert diff.to_delete == []


# ── Multiple items ────────────────────────────────────────────────────────────

def test_mixed_diff():
    new_item = _make_item(10)
    unchanged_item = _make_item(11)
    _, unchanged_key, unchanged_hash = unchanged_item
    changed_item = _make_item(12, title="New Title")
    _, changed_key, changed_hash = changed_item
    cancelled_item = _make_item(13, is_cancelled=True)
    _, cancelled_key, cancelled_hash = cancelled_item

    db_state = {
        unchanged_key: {"graph_event_id": "g1", "content_hash": unchanged_hash, "is_deleted_in_graph": 0},
        changed_key: {"graph_event_id": "g2", "content_hash": "old_hash", "is_deleted_in_graph": 0},
        cancelled_key: {"graph_event_id": "g3", "content_hash": cancelled_hash, "is_deleted_in_graph": 0},
    }

    diff = compute_diff([new_item, unchanged_item, changed_item, cancelled_item], db_state)
    assert len(diff.to_create) == 1
    assert len(diff.to_update) == 1
    assert len(diff.to_delete) == 1
    assert diff.unchanged_count == 1
