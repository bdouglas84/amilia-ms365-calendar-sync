<!-- generated-by: gsd-doc-writer -->
# Architecture

## System Overview

The Amilia Calendar Sync tool is a Python CLI that bridges Amilia facility-reservation data to a Microsoft 365 shared calendar (`rentals@hurricanewv.gov`). It pulls reservation records from the Amilia REST API, computes a diff against a local SQLite state database, and then creates, updates, or deletes calendar events on the M365 mailbox via the Microsoft Graph API. The tool runs as a two-mode CLI: a one-time `backfill` command that seeds the calendar for a date range, and an incremental `sync` command designed to be scheduled via cron.

## Component Diagram

```
┌─────────────────────────────────────────────────────────────────┐
│                          CLI (cli.py)                           │
│         argparse — backfill | sync modes, --dry-run flag        │
└──────────────────────────┬──────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────────┐
│                       Runner (runner.py)                        │
│              Orchestrates fetch → diff → act loop               │
└────────┬──────────────────┬──────────────────┬─────────────────┘
         │                  │                  │
         ▼                  ▼                  ▼
┌────────────────┐  ┌───────────────┐  ┌──────────────────────┐
│ amilia/        │  │ sync/         │  │ graph/               │
│ client.py      │  │ differ.py     │  │ auth.py              │
│ models.py      │  │ hasher.py     │  │ client.py            │
│                │  │ keys.py       │  │ mapper.py            │
│ Amilia REST    │  │               │  │                      │
│ API (HTTPS)    │  │ Pure diff     │  │ Graph REST API       │
│                │  │ logic (no IO) │  │ (HTTPS / MSAL)       │
└────────────────┘  └───────┬───────┘  └──────────────────────┘
                            │
                            ▼
                   ┌─────────────────┐
                   │ state/          │
                   │ db.py           │
                   │                 │
                   │ SQLite          │
                   │ data/sync_state │
                   │ .db             │
                   └─────────────────┘
```

## Data Flow

A single sync pass follows this sequence:

1. **CLI parses arguments** — `cli.py` resolves `from_date`/`to_date` based on mode (`backfill` uses explicit bounds; `sync` uses `SYNC_LOOKBACK_HOURS` behind today and `SYNC_WINDOW_MONTHS` ahead). It loads `Settings` from `.env` and calls `runner.run_sync()`.

2. **Runner opens a DB run record** — `db.start_run()` writes a row to `sync_runs` with mode, window bounds, and `started_at`. This audit log persists regardless of whether the run succeeds.

3. **Amilia snapshot is built** — `amilia/client.py` paginates `GET /reservations` with `showCancelled=true` so that explicit cancellations drive deletions rather than absence from the window. For `Activity`-type reservations (drop-in private party slots), a second call fetches all `dropin_registrations` keyed by `OccurrenceId`; unbooked Activity slots are filtered out here.

4. **Composite keys and content hashes are computed** — Each reservation gets a stable composite key from `sync/keys.py` (format: `{Type}-{source_id}` for `FacilityBooking`; `{Type}-{source_id}-{start_utc}` for all others) and a SHA-256 content hash from `sync/hasher.py`.

5. **Diff is computed** — `sync/differ.py` performs a pure in-memory comparison of the Amilia snapshot against the DB state loaded for the same key set. It returns a `DiffResult` with four buckets: `to_create`, `to_update`, `to_delete`, and `unchanged_count`. No I/O is performed in this step.

6. **Dry-run short-circuit** — If `--dry-run` is set, the planned actions are logged and the run is finalized without touching Graph or modifying DB sync-event rows.

7. **Graph token is acquired** — `graph/auth.py` obtains a client-credentials access token from Entra ID via MSAL. `graph/client.py` calls `ensure_categories()` to create the four Outlook calendar categories if they do not already exist.

8. **Actions are applied in order** — creates → updates → deletes. For each action, `graph/mapper.py` converts the `Reservation` model to a Graph event payload, the Graph API call is made, and the DB row is updated (insert, update, or `mark_deleted_in_graph`). 404 responses on deletes are handled gracefully — the DB is marked deleted without raising.

9. **Run record is finalized** — `db.finish_run()` writes `completed_at`, `status` (`success` or `error`), and the four action counts.

## Key Abstractions

| Abstraction | File | Description |
|---|---|---|
| `Settings` | `amilia_calendar/config.py` | Frozen dataclass loaded from `.env`. Single source of truth for all configuration. Raises `ValueError` on missing required vars. |
| `Reservation` | `amilia_calendar/amilia/models.py` | Pydantic v2 model mirroring Amilia API PascalCase fields. Uses `extra = "allow"` to tolerate undocumented fields. |
| `Registration` | `amilia_calendar/amilia/models.py` | Drop-in registration record; links an `OccurrenceId` to a `PersonInfo` for Activity-type events. |
| `derive_composite_key()` | `amilia_calendar/sync/keys.py` | Produces the idempotency anchor for every reservation. Normalizes all timestamps to UTC before encoding. |
| `content_hash()` | `amilia_calendar/sync/hasher.py` | SHA-256 of canonical reservation fields. A hash change triggers an update; no change skips the event. |
| `compute_diff()` | `amilia_calendar/sync/differ.py` | Pure function — takes Amilia snapshot + DB state, returns `DiffResult`. No I/O; fully unit-testable. |
| `DiffResult` | `amilia_calendar/sync/differ.py` | Dataclass with `to_create`, `to_update`, `to_delete`, and `unchanged_count`. |
| `SyncEvent` | `amilia_calendar/state/db.py` | Dataclass representing a row in `sync_events`. Tracks `graph_event_id`, `content_hash`, `is_cancelled`, and `is_deleted_in_graph`. |
| `run_sync()` | `amilia_calendar/runner.py` | Top-level orchestrator. Returns `RunSummary` with created/updated/deleted/skipped counts. |

## Directory Structure Rationale

```
amilia_calendar/
├── cli.py           — Argument parsing and mode dispatch. Entry point for all invocations.
├── config.py        — Settings dataclass and logging configuration. Loaded once at startup.
├── runner.py        — Orchestration layer. Coordinates all modules; the only file that touches
│                      both the Amilia client and the Graph client in the same call stack.
├── amilia/
│   ├── client.py    — Amilia REST API client. Handles pagination and HTTP errors.
│   └── models.py    — Pydantic models matching Amilia API response shapes.
├── graph/
│   ├── auth.py      — MSAL client-credentials token acquisition.
│   ├── client.py    — Graph API calls: create/update/delete events, ensure categories.
│   └── mapper.py    — Converts Amilia Reservation → Graph event payload dict.
├── state/
│   └── db.py        — SQLite schema, CRUD operations, and run-audit log.
└── sync/
    ├── differ.py    — Pure diff logic. No I/O — takes dicts, returns DiffResult.
    ├── hasher.py    — Content hash derivation (SHA-256 of stable reservation fields).
    └── keys.py      — Composite key derivation with UTC timestamp normalization.

data/
└── sync_state.db    — SQLite database (created at first run). Contains sync_events
                       and sync_runs tables.

logs/
└── amilia_sync.log  — Rotating log file (5 MB × 7 files). Also echoed to stdout.

tests/
├── conftest.py      — Shared fixtures.
├── test_differ.py   — Unit tests for compute_diff() logic.
├── test_hasher.py   — Unit tests for content_hash() stability.
└── test_keys.py     — Unit tests for derive_composite_key() and normalize_to_utc().
```

## Reservation Types

The Amilia API returns five reservation types, each handled slightly differently:

| Type | Key Format | Notes |
|---|---|---|
| `FacilityBooking` | `FacilityBooking-{ReservationId}` | `ReservationId` (e.g. `FB-2478148`) is unique per slot — start time is omitted so reschedules update in place. |
| `RentalContract` | `RentalContract-{Contract.Id}-{start_utc}` | Contract ID shared across multi-slot bookings; start time disambiguates. |
| `AdminBooking` | `AdminBooking-{AdminBooking.Id}-{start_utc}` | Staff-created bookings; same multi-slot pattern. |
| `Activity` | `Activity-{Activity.Id}-{start_utc}` | Drop-in private party slots. Only synced when a matching `Registration` (with `OccurrenceId`) exists. |
| `ClientReservation` | `ClientReservation-{ClientReservation.Id}-{start_utc}` | Sub-object ID field requires verification against live API data. |

## SQLite Schema

Two tables provide all persistent state:

**`sync_events`** — one row per reservation slot, keyed by `composite_key`:
- `graph_event_id` — the Graph calendar event ID returned at creation time
- `content_hash` — last-synced hash; drives update detection
- `is_cancelled` / `is_deleted_in_graph` — deletion state flags

**`sync_runs`** — audit log with one row per invocation:
- Records mode, window bounds, start/end timestamps, status, and per-action counts
- Written at run start and finalized at run end (even on error)

## Outlook Category Mapping

The mapper assigns one of four Outlook categories to each event based on reservation type and location name:

| Category | Trigger |
|---|---|
| `Field Rental` | Location name contains "Field" (checked after "Shelter" to avoid false matches) |
| `Shelter Rental` | Location name contains "Shelter" |
| `Complex Rental` | All other `FacilityBooking` / `RentalContract` / `AdminBooking` types |
| `Private Party` | `Activity` type (drop-in party slots) |

All events are created with `showAs = free` to suppress day shading in Outlook.
