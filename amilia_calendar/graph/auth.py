"""Microsoft Graph authentication via MSAL client credentials flow."""

import json
import logging
from pathlib import Path

import msal

from amilia_calendar.config import Settings

logger = logging.getLogger(__name__)

_GRAPH_SCOPE = ["https://graph.microsoft.com/.default"]
_TOKEN_CACHE_PATH = Path("./.msal_token_cache.json")


def _load_cache() -> msal.SerializableTokenCache:
    cache = msal.SerializableTokenCache()
    if _TOKEN_CACHE_PATH.exists():
        cache.deserialize(_TOKEN_CACHE_PATH.read_text(encoding="utf-8"))
    return cache


def _save_cache(cache: msal.SerializableTokenCache) -> None:
    if cache.has_state_changed:
        _TOKEN_CACHE_PATH.write_text(cache.serialize(), encoding="utf-8")


def get_access_token(settings: Settings) -> str:
    """Acquire a Graph access token using client credentials.

    Token is cached in .msal_token_cache.json and reused until near expiry.
    MSAL handles refresh automatically.
    """
    cache = _load_cache()

    app = msal.ConfidentialClientApplication(
        client_id=settings.graph_client_id,
        client_credential=settings.graph_client_secret,
        authority=f"https://login.microsoftonline.com/{settings.graph_tenant_id}",
        token_cache=cache,
    )

    # Try cache first
    result = app.acquire_token_silent(_GRAPH_SCOPE, account=None)

    if not result:
        logger.debug("No cached Graph token — acquiring new token")
        result = app.acquire_token_for_client(scopes=_GRAPH_SCOPE)

    if "access_token" not in result:
        error = result.get("error", "unknown")
        desc = result.get("error_description", "")
        raise RuntimeError(f"Graph token acquisition failed: {error} — {desc}")

    _save_cache(cache)
    logger.debug("Graph access token acquired (expires_in=%s)", result.get("expires_in"))
    return result["access_token"]
