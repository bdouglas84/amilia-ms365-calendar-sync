# Plan: Amilia → Microsoft 365 Calendar Sync

## Context

The City of Hurricane uses Amilia for facility reservation management (parks,
fields, pavilions, rooms). Staff have no visibility into bookings without
logging into Amilia. This tool provides a one-way read from the Amilia API and
writes those reservations as calendar events to the shared
`facilities@yourdomain.com` mailbox in Exchange Online, so all staff can see
facility availability in Outlook without touching Amilia.

Amilia is always the source of truth. This tool never writes back to Amilia.

---

## Environment

- **Runtime:** New Hyper-V Linux VM (Ubuntu Server 22.04 LTS recommended —
  LTS until April 2027, lightweight, familiar)
  - Recommended VM specs: 1 vCPU, 2 GB RAM, 20 GB disk — this tool is
    I/O-bound and extremely light; these specs are sufficient for years
- **Python:** 3.11+, in a virtualenv
- **Scheduler:** systemd-based cron (standard on Ubuntu Server — no WSL2
  reliability concerns)
- **Auth confirmed:**
  - Amilia: static bearer token + `X-Amilia-Origin` header (no JWT
    acquisition needed — token is long-lived, stored in `.env`)
  - Org identifier: `your-amilia-org-slug`
  - Example working curl:
    `curl -H "Authorization: Bearer <token>" -H "X-Amilia-Origin: your_admin_email@yourdomain.com" "https://app.amilia.com/api/v3/en/org/your-amilia-org-slug/reservations?perPage=5"`
  - Graph: MSAL client credentials flow (tenant ID + client ID + client
    secret from Entra ID app registration)

---

## Project Structure

```
/opt/amilia-sync/                   # or ~/amilia-sync on the VM
├── .env                            # Live credentials (never committed)
├── .env.example                    # Template, committed to repo
├── .gitignore
├── requirements.txt
├── requirements-dev.txt            # pytest, pytest-mock, ruff
│
├── amilia_calendar/
│   ├── __init__.py
│   ├── config.py                   # Load/validate .env → typed Settings dataclass
│   ├── cli.py                      # CLI entrypoint: backfill | sync, --dry-run, --from, --to
│   ├── runner.py                   # Orchestrator: amilia fetch → diff → graph actions → log summary
│   │
│   ├── amilia/
│   │   ├── __init__.py
│   │   ├── client.py               # Paginated GET reservations; yields items; retries on 429
│   │   └── models.py               # Pydantic v2 models for Reservation, Location, BookingType, etc.
│   │
│   ├── graph/
│   │   ├── __init__.py
│   │   ├── auth.py                 # MSAL ConfidentialClientApplication + token cache
│   │   ├── client.py               # CRUD on /users/{mailbox}/calendar/events
│   │   └── mapper.py               # Reservation → Graph event dict (subject, body, start/end, etc.)
│   │
│   ├── state/
│   │   ├── __init__.py
│   │   └── db.py                   # SQLite init, schema, CRUD for sync_events + sync_runs tables
│   │
│   └── sync/
│       ├── __init__.py
│       ├── keys.py                 # Composite key derivation by reservation Type
│       ├── hasher.py               # SHA-256 of relevant fields for change detection
│       └── differ.py              # Pure diff: amilia snapshot vs DB state → to_create/update/delete
│
├── tests/
│   ├── conftest.py                 # Fixtures, sample reservation JSON
│   ├── test_keys.py
│   ├── test_hasher.py
│   ├── test_differ.py
│   └── fixtures/
│       └── sample_reservations.json   # Anonymized real responses (populated before impl)
│
├── logs/                           # Created at runtime
│   └── .gitkeep
└── data/
    └── sync_state.db               # Created at runtime (gitignored)
```

---

## sync_state.db Schema

```sql
CREATE TABLE IF NOT EXISTS sync_events (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    composite_key       TEXT NOT NULL UNIQUE,  -- "RentalContract-4821-2026-06-15T13:00:00+00:00"
    reservation_type    TEXT NOT NULL,          -- RentalContract | AdminBooking | etc.
    amilia_source_id    TEXT,                   -- type-specific ID used in the key
    amilia_start        TEXT NOT NULL,          -- ISO 8601 UTC (normalized at ingest)
    graph_event_id      TEXT UNIQUE,            -- null until Graph confirms creation
    content_hash        TEXT NOT NULL,          -- SHA-256 for change detection
    is_cancelled        INTEGER NOT NULL DEFAULT 0,
    is_deleted_in_graph INTEGER NOT NULL DEFAULT 0,
    created_at          TEXT NOT NULL DEFAULT (datetime('now')),
    last_synced_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_composite_key ON sync_events(composite_key);
CREATE INDEX IF NOT EXISTS idx_graph_event_id ON sync_events(graph_event_id);
CREATE INDEX IF NOT EXISTS idx_amilia_start ON sync_events(amilia_start);

CREATE TABLE IF NOT EXISTS sync_runs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    run_mode        TEXT NOT NULL,   -- backfill | sync
    dry_run         INTEGER NOT NULL DEFAULT 0,
    window_start    TEXT NOT NULL,
    window_end      TEXT NOT NULL,
    started_at      TEXT NOT NULL DEFAULT (datetime('now')),
    completed_at    TEXT,
    status          TEXT,            -- success | error | partial
    created_count   INTEGER DEFAULT 0,
    updated_count   INTEGER DEFAULT 0,
    deleted_count   INTEGER DEFAULT 0,
    skipped_count   INTEGER DEFAULT 0,
    error_message   TEXT
);
```

---

## .env.example

```dotenv
# ─── Amilia API ──────────────────────────────────────────────────────────────
AMILIA_ORG_ID=your-amilia-org-slug
AMILIA_BEARER_TOKEN=your_static_bearer_token_here
AMILIA_ORIGIN_EMAIL=your_admin_email@yourdomain.com

# ─── Microsoft Graph / Entra ID ──────────────────────────────────────────────
GRAPH_TENANT_ID=your-tenant-id-guid
GRAPH_CLIENT_ID=your-app-registration-client-id-guid
GRAPH_CLIENT_SECRET=your-client-secret-value
TARGET_MAILBOX=facilities@yourdomain.com

# ─── Sync Behavior ───────────────────────────────────────────────────────────
SYNC_WINDOW_MONTHS=12
SYNC_LOOKBACK_HOURS=4      # How far back incremental sync looks for late-arriving changes

# ─── State / Logging ─────────────────────────────────────────────────────────
DB_PATH=./data/sync_state.db
LOG_PATH=./logs/amilia_sync.log
LOG_LEVEL=INFO

# ─── Timezone ────────────────────────────────────────────────────────────────
# Applied when building Graph event start/end if Amilia returns naive timestamps
EVENT_TIMEZONE=America/New_York
```

---

## Graph Event Field Mapping

| Graph field | Source |
|---|---|
| `subject` | `Title` if present; else `"{BookingType.Name} — {Location.Name}"` |
| `start.dateTime` / `end.dateTime` | `Start` / `End`, normalized to UTC ISO 8601 |
| `start.timeZone` / `end.timeZone` | `"UTC"` always (Graph stores in UTC, displays per mailbox tz) |
| `isAllDay` | `AllDay` |
| `location.displayName` | `Location.Name` (+ `Location.Address` if present) |
| `body.content` | `BookingType.Name`, client name/contact, `Contract.ContractNumber`, `Type`, `composite_key` |
| `categories` | Skip for now — low ROI, can add later |

---

## Composite Key Strategy

```python
# keys.py — derive per Type
match reservation["Type"]:
    case "RentalContract":
        source_id = reservation["Contract"]["Id"]
    case "AdminBooking":
        source_id = reservation["AdminBooking"]["Id"]
    case "FacilityBooking":
        source_id = reservation["AdminBooking"]["Id"]  # verify field name from real data
    case "ClientReservation":
        source_id = reservation["ClientReservation"]["Id"]  # verify field name from real data
    case "Activity":
        source_id = f"{reservation['Activity']['Id']}"
    case _:
        source_id = "unknown"

start_utc = normalize_to_utc(reservation["Start"]).isoformat()
composite_key = f"{reservation['Type']}-{source_id}-{start_utc}"
```

**Critical:** normalize `Start` to UTC before building the key to prevent
key drift if Amilia ever returns the same moment with a different offset.

---

## Sync Flow

### backfill mode
1. Pull all reservations in window (today → +N months), `showCancelled=true`, fully paginated
2. For each item: derive composite key → check DB → if absent: create Graph event → insert DB row; if present: compare hash → update if changed
3. Log counts to `sync_runs`

### sync mode (cron every 15 min)
1. Pull reservations for rolling window (today − `SYNC_LOOKBACK_HOURS` → today + `SYNC_WINDOW_MONTHS`), `showCancelled=true`
2. Diff against DB:
   - Key not in DB → **create** Graph event, insert row
   - Key in DB, hash changed → **update** Graph event, update row
   - Key in DB, `IsCancelled: true`, not yet deleted → **delete** Graph event, mark row
3. Log summary: created N / updated N / deleted N / skipped N

### --dry-run
Available on both modes. Computes full diff and logs all planned actions.
No Graph calls, no DB writes.

---

## Cron Setup (on the Linux VM)

```cron
# /etc/cron.d/amilia-sync
*/15 * * * * amilia /opt/amilia-sync/.venv/bin/python /opt/amilia-sync/amilia_calendar/cli.py sync >> /opt/amilia-sync/logs/cron.log 2>&1
```

**Log rotation** (`/etc/logrotate.d/amilia-sync`):

```
/opt/amilia-sync/logs/*.log {
    daily
    rotate 14
    compress
    delaycompress
    missingok
    notifempty
    create 0640 amilia amilia
}
```

Or use Python's `RotatingFileHandler(maxBytes=5_242_880, backupCount=7)` in
`config.py` if you want no system dependency.

---

## Open Questions to Verify Before Implementation

These require an actual API response from the `your-amilia-org-slug` org.
Run `curl` with `perPage=20` and inspect the JSON before building the models.

1. **`ClientReservation` ID field name** — the spec flags this as unknown.
   What is the ID field inside the `ClientReservation` sub-object?
2. **`FacilityBooking` sub-object** — does it use `AdminBooking.Id` or its
   own field? Verify from a real response.
3. **Timestamp format** — are `Start`/`End` in UTC (`Z` suffix), with an
   explicit offset (`-05:00`), or naive? Inspect a real item.
4. **Composite key uniqueness** — after pulling real data, run a quick
   dedup check: any composite_key that appears more than once means the
   derivation needs an additional component (e.g., `Location.Id` for Activity).
5. **`Paging.Next` format** — is it a full URL or a cursor token?

---

## Entra ID App Registration Checklist (prereq before first run)

1. Register app in Entra ID admin center
2. Add API permission: `Calendars.ReadWrite` (Application, not Delegated)
3. Grant admin consent
4. **Scope the permission** to only `facilities@yourdomain.com` using an
   application access policy in Exchange Online PowerShell:
   ```powershell
   New-ApplicationAccessPolicy -AppId <client-id> `
       -PolicyScopeGroupId facilities@yourdomain.com `
       -AccessRight RestrictAccess `
       -Description "Amilia sync — rentals calendar only"
   ```
   This is a security requirement for a government environment — without it,
   the app registration has `Calendars.ReadWrite` for every mailbox in the tenant.
5. Create a client secret, note the expiry date (max 24 months)

---

## Risk Flags

| Risk | Severity | Mitigation |
|---|---|---|
| Composite key drift if Amilia changes timestamp format | High | Normalize to UTC before key derivation |
| `ClientReservation` / `FacilityBooking` ID fields unverified | High | Inspect real API response first; log loud warning on unknown Type |
| `Calendars.ReadWrite` scoped to all mailboxes without access policy | High | Apply `New-ApplicationAccessPolicy` before going live |
| Graph client secret expiry silently breaks sync | Medium | Log warning 30 days before expiry; calendar-remind yourself |
| Cron overlap if a run takes >15 min | Low | Use `flock` on the cron entry to prevent overlapping processes |
| MSAL token cache not process-safe | Low | Acceptable — worst case is redundant token refresh, not data loss |

---

## Unit Tests (required before implementation is done)

- `test_keys.py` — one test per reservation Type including unknown type fallback
- `test_hasher.py` — hash stability across calls, sensitivity to field changes
- `test_differ.py` — all four diff paths: new, changed, cancelled, no-change

No live API or Graph calls in tests — all driven by fixture JSON.

---

## VM Specs Recommendation

For the Hyper-V VM running this job:
- **OS:** Ubuntu Server 22.04 LTS (supported until April 2027; upgrade path clear)
- **vCPUs:** 1 (this job is network-bound, single-threaded)
- **RAM:** 2 GB
- **Disk:** 20 GB (dynamic VHDX)
- **Network:** Access to internet (for Amilia API + Microsoft Graph) and your AD domain is not required
- **User:** Create a dedicated service account (e.g., `amilia`) — do not run as root
- Consider this VM as a general-purpose "jobs runner" for future scheduled tasks
