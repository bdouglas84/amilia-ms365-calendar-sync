"""Load and validate configuration from .env."""

import logging
import logging.handlers
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def _require(name: str) -> str:
    val = os.getenv(name)
    if not val:
        raise ValueError(f"Required environment variable {name!r} is not set. Check your .env file.")
    return val


def _optional(name: str, default: str) -> str:
    return os.getenv(name, default)


@dataclass(frozen=True)
class Settings:
    # Amilia
    amilia_org_id: str
    amilia_bearer_token: str
    amilia_origin_email: str

    # Graph / Entra ID
    graph_tenant_id: str
    graph_client_id: str
    graph_client_secret: str
    target_mailbox: str

    # Sync behavior
    sync_window_months: int
    sync_lookback_hours: int

    # State / logging
    db_path: Path
    log_path: Path
    log_level: str

    # Timezone fallback for naive Amilia timestamps
    event_timezone: str

    @classmethod
    def load(cls) -> "Settings":
        return cls(
            amilia_org_id=_require("AMILIA_ORG_ID"),
            amilia_bearer_token=_require("AMILIA_BEARER_TOKEN"),
            amilia_origin_email=_require("AMILIA_ORIGIN_EMAIL"),
            graph_tenant_id=_require("GRAPH_TENANT_ID"),
            graph_client_id=_require("GRAPH_CLIENT_ID"),
            graph_client_secret=_require("GRAPH_CLIENT_SECRET"),
            target_mailbox=_require("TARGET_MAILBOX"),
            sync_window_months=int(_optional("SYNC_WINDOW_MONTHS", "12")),
            sync_lookback_hours=int(_optional("SYNC_LOOKBACK_HOURS", "4")),
            db_path=Path(_optional("DB_PATH", "./data/sync_state.db")),
            log_path=Path(_optional("LOG_PATH", "./logs/amilia_sync.log")),
            log_level=_optional("LOG_LEVEL", "INFO"),
            event_timezone=_optional("EVENT_TIMEZONE", "America/New_York"),
        )


def configure_logging(settings: Settings) -> None:
    """Set up structured logging to stdout and a rotating file."""
    settings.log_path.parent.mkdir(parents=True, exist_ok=True)

    fmt = logging.Formatter(
        fmt="%(asctime)s %(levelname)-8s %(name)s %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )

    root = logging.getLogger()
    root.setLevel(settings.log_level.upper())

    # Stdout handler
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    root.addHandler(sh)

    # Rotating file handler — 5 MB × 7 files, no system logrotate dependency
    fh = logging.handlers.RotatingFileHandler(
        settings.log_path,
        maxBytes=5 * 1024 * 1024,
        backupCount=7,
        encoding="utf-8",
    )
    fh.setFormatter(fmt)
    root.addHandler(fh)
