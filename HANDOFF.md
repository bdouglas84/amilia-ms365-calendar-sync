# Handoff Document — Amilia API Calendar Sync
Date: 2026-06-17 (updated end of session 6)

Use this document to resume work in a fresh Claude Code session.

---

## What This Project Is

A Python CLI tool that syncs Amilia facility reservation data into the shared `rentals@hurricanewv.gov` Microsoft 365 calendar. One-way only — reads from Amilia, writes to Graph. Staff see facility bookings in Outlook without logging into Amilia.

---

## Current State

**Code is correct and deployed. Calendar and DB are currently EMPTY — OWA was manually cleared at end of session 6 to wipe duplicates caused by test activity. A clean backfill must be run at the start of next session before doing anything else.**

- Code: `~/work/AmiliaAPICalendar/` (WSL2) and `/opt/amilia-sync/` (VM)
- GitHub: `COH-Developer/AmiliaAPICalendar` (private)
- 31 unit tests passing
- `.env` on VM has all credentials filled in
- VM: `10.24.28.13`, SSH as `amilia@` using `~/.ssh/id_ed25519_coh`
- SSH as `admin_cohit@` for sudo tasks (requires interactive password)
- Git push requires: `GIT_SSH_COMMAND="ssh -i ~/.ssh/id_ed25519_coh" git push`
- DB: `/opt/amilia-sync/data/sync_state.db` — currently empty (cleared with calendar)

---

## First Thing Next Session

1. Clear DB (calendar is already empty from OWA)
2. Run clean backfill
3. Run sync twice and confirm second run is `created=0 updated=0 deleted=0`

```bash
ssh -i ~/.ssh/id_ed25519_coh amilia@10.24.28.13
cd /opt/amilia-sync
.venv/bin/python3 -c "
import sqlite3
conn = sqlite3.connect('data/sync_state.db')
conn.execute('DELETE FROM sync_events')
conn.execute('DELETE FROM sync_runs')
conn.commit()
conn.close()
print('DB cleared')
"
.venv/bin/python -m amilia_calendar.cli backfill
```

Then run sync twice:
```bash
.venv/bin/python -m amilia_calendar.cli sync
.venv/bin/python -m amilia_calendar.cli sync
```

Second sync should be fully idle (`created=0 updated=0 deleted=0 skipped=N`).

---

## What Was Done Session 6 (2026-06-17)

### Bug fixes committed (all on `main`, deployed to VM)

- **Duplicate event on reschedule fixed** — Composite key for non-Activity reservations no longer includes start time. Previously `{Type}-{source_id}-{start_utc}`, now `{Type}-{source_id}`. When a booking is rescheduled in Amilia, the key is stable, hash changes, and the existing Graph event is updated in place. Activity reservations still include start time (Activity.Id is not unique per occurrence).

- **Re-activated event re-creation (differ bug)** — If Amilia marks a reservation IsCancelled=True (Graph event deleted, `is_deleted_in_graph=1`), then un-cancels it, the differ now correctly routes it to `to_create` rather than trying to PATCH a dead Graph ID.

- **404-safe deletes (runner bug)** — When a delete returns 404 (Graph event already gone), `mark_deleted_in_graph` is now called so the DB is cleaned up and the dead delete isn't retried every sync. Previously it errored and retried forever.

### Key change note
The composite key format changed. Any DB from before session 6 is incompatible — must clear and backfill. This was done during session 6.

### What caused the duplicate mess this session
- A test booking was created and moved multiple times to verify the duplicate fix
- Multiple backfills were run without clearing the calendar first, creating orphaned events
- Amilia's API returned inconsistent IsCancelled state for some events during the test period, causing the same events to be deleted and re-created repeatedly
- OWA confirmed large numbers of duplicates — some with categories, some without
- Calendar cleared manually via OWA at end of session. DB still needs to be cleared next session.

---

## Infrastructure Summary

| Component | Detail |
|---|---|
| VM | Ubuntu 22.04, 10.24.28.13, Hyper-V Gen 2 |
| App dir | `/opt/amilia-sync/` owned by `amilia` user |
| Python | 3.11 venv at `/opt/amilia-sync/.venv/` |
| Credentials | `/opt/amilia-sync/.env` (never committed) |
| GitHub remote | `git@github.com:COH-Developer/AmiliaAPICalendar.git` |
| Entra App | `Amilia Calendar Sync`, AppId: `ec04f5ee-3109-42cd-aa7d-fdf51c8c2eac` |
| Scope group | `amilia-sync-scope@cityofhurricane.onmicrosoft.com` |
| Target mailbox | `rentals@hurricanewv.gov` |
| Mailbox timezone | Eastern — confirmed correct |

---

## Remaining Steps (after backfill verified clean)

1. **Configure cron** — requires `admin_cohit` sudo interactively. Create `/etc/cron.d/amilia-sync`:
```
*/15 * * * * amilia /opt/amilia-sync/.venv/bin/python -m amilia_calendar.cli sync >> /opt/amilia-sync/logs/cron.log 2>&1
```
2. **Monitor first 3–5 sync runs** — check logs and calendar

---

## Event Category Logic (Location-Based)

| Category | Color | Preset | Trigger |
|---|---|---|---|
| Shelter Rental | Teal | preset5 | `"Shelter"` in Location.Name — checked FIRST |
| Field Rental | Red | preset0 | `"Field"` in Location.Name |
| Private Party | Blue | preset7 | `Type == "Activity"` |
| Complex Rental | DarkBlue | preset22 | Everything else (whole complex) |

**Important:** Shelter is checked before Field because some shelter location names contain "Field" (e.g. "Shelter 3 - Upper Baseball Fields").

**Shelter rentals are always all-day events** regardless of Amilia's time slot.

---

## Drop-in Filter Logic

- Amilia serves Private Party sprayground slots daily regardless of booking status
- `/org/{id}/registrations` endpoint returns drop-in bookings with `DropIn.OccurrenceId`
- OccurrenceId matches the numeric suffix of the `AC-XXXXXXX` reservation ID
- Sync fetches registrations for the past 365 days and builds a `dict[OccurrenceId → Registration]`
- Activity reservations whose OccurrenceId is not in that dict are skipped

---

## DB Maintenance Note

If the calendar is ever manually cleared, the DB must also be cleared or events will never re-sync (they show as "unchanged" with stale Graph IDs). Use the script above under "First Thing Next Session".

The preferred clear procedure uses the Python script via `graph_client.delete_event` to delete tracked Graph events first, then clears the DB. This is safer than clearing just the DB because it avoids orphaned Graph events:

```bash
ssh -i ~/.ssh/id_ed25519_coh amilia@10.24.28.13
cd /opt/amilia-sync
.venv/bin/python3 -c "
import sys; sys.path.insert(0, '.')
from amilia_calendar.config import Settings
from amilia_calendar.graph import auth as graph_auth
from amilia_calendar.graph.client import delete_event
import sqlite3

settings = Settings.load()
token = graph_auth.get_access_token(settings)
conn = sqlite3.connect(str(settings.db_path))
rows = conn.execute('SELECT graph_event_id FROM sync_events WHERE graph_event_id IS NOT NULL AND is_deleted_in_graph = 0').fetchall()
deleted = 0
for r in rows:
    try:
        delete_event(token, settings.target_mailbox, r[0])
        deleted += 1
    except Exception:
        pass
conn.execute('DELETE FROM sync_events')
conn.execute('DELETE FROM sync_runs')
conn.commit(); conn.close()
print(f'Deleted {deleted} Graph events, DB cleared')
"
.venv/bin/python -m amilia_calendar.cli backfill
```

---

## Credential Notes

- `GRAPH_CLIENT_ID` = GUID from Entra Overview → **Application (client) ID**
- `GRAPH_CLIENT_SECRET` = the `h_H8Q~...` style **Value** from Certificates & Secrets (NOT the Secret ID GUID)
- Secret expires in ~24 months — set a calendar reminder

---

## Key Files

- `PLAN.md` — full architecture rationale
- `amilia_calendar/sync/keys.py` — composite key logic (non-Activity keys: `{Type}-{source_id}` only)
- `amilia_calendar/sync/differ.py` — three-way diff logic (handles re-activation and deleted events)
- `amilia_calendar/amilia/models.py` — Pydantic models (includes Registration + PersonInfo)
- `amilia_calendar/amilia/client.py` — `fetch_reservations` + `fetch_dropin_registrations`
- `amilia_calendar/graph/mapper.py` — Reservation → Graph event (categories, subject, body, showAs)
- `amilia_calendar/graph/client.py` — Graph CRUD + `ensure_categories()`
- `amilia_calendar/runner.py` — orchestration flow
- `.env.example` — all required config variables with comments
- `Kanban.md` in Obsidian vault (`/mnt/c/Users/bdouglas/ObsidianVaults/Brent/Work/Projects/Amilia API Calendar/Kanban.md`)
