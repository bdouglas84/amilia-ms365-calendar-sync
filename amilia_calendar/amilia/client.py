"""Amilia API client — paginated reservation fetching with retry."""

import logging
import time
from collections.abc import Iterator
from datetime import date, timedelta

import requests

from amilia_calendar.amilia.models import Registration, Reservation, RegistrationsPage, ReservationsPage
from amilia_calendar.config import Settings

logger = logging.getLogger(__name__)

BASE_URL = "https://app.amilia.com/api/v3/en"
_MAX_RETRIES = 4
_BACKOFF_BASE = 2  # seconds


def _get_headers(settings: Settings) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {settings.amilia_bearer_token}",
        "X-Amilia-Origin": settings.amilia_origin_email,
        "Accept": "application/json",
    }


def _get_with_retry(url: str, headers: dict, params: dict | None = None) -> dict:
    """GET with exponential backoff on 429/5xx."""
    for attempt in range(_MAX_RETRIES):
        resp = requests.get(url, headers=headers, params=params, timeout=30)

        if resp.status_code == 429:
            retry_after = int(resp.headers.get("Retry-After", _BACKOFF_BASE ** (attempt + 1)))
            logger.warning("Rate limited. Retrying in %ds (attempt %d/%d)", retry_after, attempt + 1, _MAX_RETRIES)
            time.sleep(retry_after)
            continue

        if resp.status_code >= 500:
            wait = _BACKOFF_BASE ** attempt
            logger.warning("Server error %d. Retrying in %ds (attempt %d/%d)", resp.status_code, wait, attempt + 1, _MAX_RETRIES)
            time.sleep(wait)
            continue

        resp.raise_for_status()
        return resp.json()

    raise RuntimeError(f"Amilia API request failed after {_MAX_RETRIES} attempts: {url}")


def fetch_reservations(
    settings: Settings,
    from_date: date,
    to_date: date,
    show_cancelled: bool = True,
    per_page: int = 100,
) -> Iterator[Reservation]:
    """Yield all Reservation objects for the given date window, fully paginated.

    Uses Paging.Next to follow pages. If Paging.Next is a cursor rather than a
    full URL, this will need adjustment — verify against a real multi-page response.
    """
    headers = _get_headers(settings)
    url = f"{BASE_URL}/org/{settings.amilia_org_id}/reservations"
    params: dict = {
        "from": from_date.isoformat(),
        "to": to_date.isoformat(),
        "showCancelled": str(show_cancelled).lower(),
        "page": 1,
        "perPage": per_page,
    }

    page_num = 1
    total_yielded = 0

    while True:
        logger.debug("Fetching reservations page %d (from=%s to=%s)", page_num, from_date, to_date)

        if page_num == 1:
            data = _get_with_retry(url, headers, params)
        else:
            # Use Paging.Next directly as a full URL (verify this assumption)
            data = _get_with_retry(next_url, headers)  # type: ignore[possibly-undefined]

        page = ReservationsPage.model_validate(data)

        for item in page.Items:
            yield item
            total_yielded += 1

        logger.debug("Page %d: %d items (total so far: %d / %d)", page_num, len(page.Items), total_yielded, page.Paging.TotalCount)

        if not page.Paging.Next:
            break

        next_url = page.Paging.Next
        page_num += 1

    logger.info(
        "Amilia fetch complete: %d reservations from %s to %s",
        total_yielded,
        from_date,
        to_date,
    )


def fetch_dropin_registrations(
    settings: Settings,
    lookback_days: int = 365,
    per_page: int = 100,
) -> dict[int, Registration]:
    """Return OccurrenceId → Registration for all active drop-in bookings.

    The registrations endpoint filters by registration creation date, not event date,
    so we look back `lookback_days` to catch bookings made well in advance.
    """
    headers = _get_headers(settings)
    url = f"{BASE_URL}/org/{settings.amilia_org_id}/registrations"
    today = date.today()
    params: dict = {
        "from": (today - timedelta(days=lookback_days)).isoformat(),
        "to": today.isoformat(),
        "perPage": per_page,
    }

    booked: dict[int, Registration] = {}
    page_num = 1

    while True:
        logger.debug("Fetching registrations page %d", page_num)

        if page_num == 1:
            data = _get_with_retry(url, headers, params)
        else:
            data = _get_with_retry(next_url, headers)  # type: ignore[possibly-undefined]

        page = RegistrationsPage.model_validate(data)

        for reg in page.Items:
            if (
                not reg.IsCancelled
                and reg.RegistrationType == "DropIn"
                and reg.DropIn is not None
            ):
                booked[reg.DropIn.OccurrenceId] = reg

        if not page.Paging.Next:
            break

        next_url = page.Paging.Next
        page_num += 1

    logger.info("Fetched %d booked drop-in registrations (lookback %d days)", len(booked), lookback_days)
    return booked
