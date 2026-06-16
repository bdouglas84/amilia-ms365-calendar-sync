"""Microsoft Graph calendar event CRUD operations."""

import logging
import time
from typing import Optional

import requests

logger = logging.getLogger(__name__)

_GRAPH_BASE = "https://graph.microsoft.com/v1.0"
_MAX_RETRIES = 4
_BACKOFF_BASE = 2


def _headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }


def _request_with_retry(method: str, url: str, token: str, **kwargs) -> Optional[dict]:
    """Execute an HTTP request with exponential backoff on 429/5xx."""
    for attempt in range(_MAX_RETRIES):
        resp = requests.request(method, url, headers=_headers(token), timeout=30, **kwargs)

        if resp.status_code == 429:
            retry_after = int(resp.headers.get("Retry-After", _BACKOFF_BASE ** (attempt + 1)))
            logger.warning("Graph rate limited. Retrying in %ds", retry_after)
            time.sleep(retry_after)
            continue

        if resp.status_code >= 500:
            wait = _BACKOFF_BASE ** attempt
            logger.warning("Graph server error %d. Retrying in %ds", resp.status_code, wait)
            time.sleep(wait)
            continue

        if resp.status_code == 204:
            return None  # DELETE returns no content

        resp.raise_for_status()
        return resp.json()

    raise RuntimeError(f"Graph request failed after {_MAX_RETRIES} attempts: {method} {url}")


def create_event(token: str, mailbox: str, event_body: dict) -> str:
    """Create a calendar event. Returns the Graph event ID."""
    url = f"{_GRAPH_BASE}/users/{mailbox}/calendar/events"
    result = _request_with_retry("POST", url, token, json=event_body)
    event_id = result["id"]  # type: ignore[index]
    logger.debug("Created Graph event %s", event_id)
    return event_id


def update_event(token: str, mailbox: str, event_id: str, event_body: dict) -> None:
    """Update an existing calendar event via PATCH."""
    url = f"{_GRAPH_BASE}/users/{mailbox}/calendar/events/{event_id}"
    _request_with_retry("PATCH", url, token, json=event_body)
    logger.debug("Updated Graph event %s", event_id)


def delete_event(token: str, mailbox: str, event_id: str) -> None:
    """Delete a calendar event."""
    url = f"{_GRAPH_BASE}/users/{mailbox}/calendar/events/{event_id}"
    _request_with_retry("DELETE", url, token)
    logger.debug("Deleted Graph event %s", event_id)


# Outlook master category definitions — preset numbers from Graph API enum:
# preset0=Red, preset5=Teal, preset7=Blue, preset22=DarkBlue
_MASTER_CATEGORIES = [
    {"displayName": "Field Rental",   "color": "preset0"},   # Red
    {"displayName": "Shelter Rental", "color": "preset5"},   # Teal
    {"displayName": "Private Party",  "color": "preset7"},   # Blue
    {"displayName": "Complex Rental", "color": "preset22"},  # DarkBlue
]


def ensure_categories(token: str, mailbox: str) -> None:
    """Create or correct Outlook master categories for rental types.

    Creates missing categories and patches any existing ones whose color
    doesn't match — handles the case where categories were created with
    wrong preset numbers in a prior run.
    """
    url = f"{_GRAPH_BASE}/users/{mailbox}/outlook/masterCategories"
    result = _request_with_retry("GET", url, token)
    existing = {c["displayName"]: c for c in (result.get("value") or [])}

    for cat in _MASTER_CATEGORIES:
        name = cat["displayName"]
        if name not in existing:
            _request_with_retry("POST", url, token, json=cat)
            logger.info("Created Outlook category: %s (%s)", name, cat["color"])
        elif existing[name].get("color") != cat["color"]:
            cat_id = existing[name]["id"]
            _request_with_retry("PATCH", f"{url}/{cat_id}", token, json={"color": cat["color"]})
            logger.info("Fixed Outlook category color: %s → %s", name, cat["color"])
