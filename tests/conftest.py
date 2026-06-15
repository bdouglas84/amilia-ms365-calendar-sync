"""Shared fixtures for all tests."""

import json
from pathlib import Path

import pytest

from amilia_calendar.amilia.models import Reservation

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def load_reservation(index: int) -> Reservation:
    data = json.loads((FIXTURES_DIR / "sample_reservations.json").read_text())
    return Reservation.model_validate(data[index])


@pytest.fixture
def rental_contract():
    return load_reservation(0)  # RentalContract, active


@pytest.fixture
def admin_booking():
    return load_reservation(1)  # AdminBooking, active


@pytest.fixture
def facility_booking():
    return load_reservation(2)  # FacilityBooking, active


@pytest.fixture
def activity():
    return load_reservation(3)  # Activity, active


@pytest.fixture
def cancelled_contract():
    return load_reservation(4)  # RentalContract, IsCancelled=True


@pytest.fixture
def client_reservation():
    return load_reservation(5)  # ClientReservation, active
