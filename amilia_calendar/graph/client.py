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


# Outlook master category definitions — preset numbers map to fixed Outlook colors.
# preset0=Red, preset4=Teal (closest to Cyan), preset6=Blue, preset20=DarkBlue
_MASTER_CATEGORIES = [
    {"displayName": "Field Rental",   "color": "preset0"},   # Red
    {"displayName": "Shelter Rental", "color": "preset4"},   # Teal (closest to Cyan)
    {"displayName": "Private Party",  "color": "preset6"},   # Blue
    {"displayName": "Complex Rental", "color": "preset20"},  # DarkBlue
]


def ensure_categories(token: str, mailbox: str) -> None:
    """Create Outlook master categories for rental types if they don't already exist."""
    url = f"{_GRAPH_BASE}/users/{mailbox}/outlook/masterCategories"
    result = _request_with_retry("GET", url, token)
    existing = {c["displayName"] for c in (result.get("value") or [])}

    for cat in _MASTER_CATEGORIES:
        if cat["displayName"] not in existing:
            _request_with_retry("POST", url, token, json=cat)
            logger.info("Created Outlook category: %s", cat["displayName"])
