<!-- generated-by: gsd-doc-writer -->
# Amilia MS365 Calendar Sync

Syncs Amilia facility reservations to a Microsoft 365 shared calendar via the Microsoft Graph API.

## Prerequisites

- Python >= 3.12
- An Amilia organization with a static bearer token
- An Entra ID (Azure AD) app registration with `Calendars.ReadWrite` permission for the target mailbox
- Access to the target M365 shared mailbox (e.g., `facilities@yourdomain.com`)

## Installation

```bash
git clone <repo-url>
cd AmiliaAPICalendar
pip install -r requirements.txt
```

For development (includes pytest and ruff):

```bash
pip install -r requirements-dev.txt
```

## Configuration

Copy `.env.example` to `.env` and fill in all required values:

```bash
cp .env.example .env
```

| Variable | Required | Default | Description |
|---|---|---|---|
| `AMILIA_ORG_ID` | Yes | — | Amilia organization slug |
| `AMILIA_BEARER_TOKEN` | Yes | — | Static Amilia API bearer token |
| `AMILIA_ORIGIN_EMAIL` | Yes | — | Admin email sent as request origin header |
| `GRAPH_TENANT_ID` | Yes | — | Entra ID tenant GUID |
| `GRAPH_CLIENT_ID` | Yes | — | App registration client ID GUID |
| `GRAPH_CLIENT_SECRET` | Yes | — | App registration client secret |
| `TARGET_MAILBOX` | Yes | — | M365 mailbox to write calendar events to |
| `SYNC_WINDOW_MONTHS` | No | `12` | How many months ahead to sync |
| `SYNC_LOOKBACK_HOURS` | No | `4` | How far back incremental sync looks for late-arriving changes |
| `DB_PATH` | No | `./data/sync_state.db` | SQLite state database path |
| `LOG_PATH` | No | `./logs/amilia_sync.log` | Rotating log file path (5 MB x 7 files) |
| `LOG_LEVEL` | No | `INFO` | Python logging level |
| `EVENT_TIMEZONE` | No | `America/New_York` | Timezone applied to naive Amilia timestamps |

## Quick Start

**One-time backfill** — populate the calendar from today through the sync window:

```bash
python -m amilia_calendar.cli backfill
```

Backfill a specific date range:

```bash
python -m amilia_calendar.cli backfill --from 2026-01-01 --to 2026-12-31
```

**Incremental sync** — intended for cron, processes changes within the lookback window:

```bash
python -m amilia_calendar.cli sync
```

**Dry run** — log planned actions without writing to Graph or the database:

```bash
python -m amilia_calendar.cli sync --dry-run
python -m amilia_calendar.cli backfill --dry-run
```

Each run prints a summary line on exit:

```
Done. created=12 updated=3 deleted=1 skipped=47
```

## Cron Setup

Run incremental sync every hour (adjust path as needed):

```
0 * * * * cd /path/to/amilia-ms365-calendar-sync && PYTHONPATH=. python -m amilia_calendar.cli sync >> /dev/null 2>&1
```

Logs are written to `LOG_PATH` automatically; no separate cron logging required.

## Security

- `.env` contains your API credentials and must never be committed — it is in `.gitignore`
- `.msal_token_cache.json` is written automatically by MSAL and contains cached OAuth tokens — also gitignored
- The Entra ID app registration should be scoped to the specific mailbox only (via `New-ApplicationAccessPolicy`) rather than granted tenant-wide calendar access

## Project Structure

```
amilia_calendar/
  amilia/       # Amilia API client and data models
  graph/        # Microsoft Graph auth, client, and event mapper
  sync/         # Diff engine, content hasher, and composite key derivation
  state/        # SQLite state management (sync_events + sync_runs tables)
  config.py     # Settings loaded from .env
  cli.py        # CLI entrypoint (backfill / sync subcommands)
  runner.py     # Orchestration: fetch → diff → Graph actions
data/           # SQLite database (gitignored)
logs/           # Rotating log files (gitignored)
tests/          # pytest test suite
```

## Running Tests

```bash
pytest
```

Tests cover the diff engine, content hasher, and composite key logic. No live API calls are made during tests.
