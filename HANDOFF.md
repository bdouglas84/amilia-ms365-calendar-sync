# Handoff Document — Amilia API Calendar Sync
Date: 2026-06-17 (updated end of session 8)

Use this document to resume work in a fresh Claude Code session.

---

## Current State

**Code is correct, deployed, and live. Calendar has 184 events. Cron confirmed healthy (`skipped=184`). No pending fixes.**

- Code: `~/work/AmiliaAPICalendar/` (WSL2) and `/opt/amilia-sync/` (VM)
- GitHub: `COH-Developer/AmiliaAPICalendar` (private)
- VM: `10.24.28.13`, SSH as `amilia@` using `~/.ssh/id_ed25519_coh`
- SSH as `admin_cohit@` for sudo tasks (requires interactive password)
- Git push requires: `GIT_SSH_COMMAND="ssh -i ~/.ssh/id_ed25519_coh" git push`
- DB: `/opt/amilia-sync/data/sync_state.db` — 183 rows, healthy
- Cron: `/etc/cron.d/amilia-sync` — configured, but see **Pending Fix** below
- Cron log: `/opt/amilia-sync/logs/cron.log`

---

## Cron Status — Healthy

Cron runs every 15 minutes and is confirmed idle. Last verified: 2026-06-17 23:30 UTC.

```
INFO amilia_calendar.runner sync complete: created=0 updated=0 deleted=0 skipped=184
```

---

## What This Project Is

A Python CLI tool that syncs Amilia facility reservation data into the shared `rentals@hurricanewv.gov` Microsoft 365 calendar. One-way only — reads from Amilia, writes to Graph. Staff see facility bookings in Outlook without logging into Amilia.

---

## Monitoring

Check cron log after next `:00`, `:15`, `:30`, or `:45`:
```bash
ssh -i ~/.ssh/id_ed25519_coh amilia@10.24.28.13
tail -f /opt/amilia-sync/logs/cron.log
```

A healthy run looks like:
```
INFO amilia_calendar.runner sync complete: created=0 updated=0 deleted=0 skipped=183
```

---

## What Was Done Session 7 (2026-06-17)

### Bugs found and fixed

- **Fragile 404 detection (runner.py)** — `"404" in str(exc)` replaced with `except requests.HTTPError as exc: if exc.response.status_code == 404`. Graph event IDs are Base64-like strings that can contain the digit sequence "404" by chance, which would false-trigger the already-deleted branch and silently mark events as deleted in DB when they weren't.

- **Composite key collision for multi-occurrence bookings (keys.py)** — `AdminBooking.Id`, `ClientReservation.Id`, and `Contract.Id` are booking-level IDs shared across all time slots in a multi-occurrence booking. Session 6's fix (remove start_utc for all non-Activity types) caused all slots of the same booking to collapse to one composite key. Only the last slot written to DB was tracked; all others created orphaned Graph events on every sync, producing visible duplicates in Outlook (confirmed: HPD First Responders on Field 2 had 24 slots all colliding). Fixed by: only `FacilityBooking` omits start_utc (its `ReservationId` is per-slot unique); all other types include start_utc.

### Key format (current, correct)

| Type | Key format | Reason |
|---|---|---|
| FacilityBooking | `FacilityBooking-{ReservationId}` | ReservationId (e.g. FB-2478148) is unique per slot |
| Activity | `Activity-{Activity.Id}-{start_utc}` | Activity.Id repeats across occurrences |
| AdminBooking | `AdminBooking-{AdminBooking.Id}-{start_utc}` | Booking ID shared across slots |
| ClientReservation | `ClientReservation-{ClientReservation.Id}-{start_utc}` | Booking ID shared across slots |
| RentalContract | `RentalContract-{Contract.Id}-{start_utc}` | Contract ID shared across slots |

### Reschedule behaviour (by design)

- **FacilityBooking** — rescheduled slot produces same key → event updated in place
- **All other types** — rescheduled slot produces new key → old event deleted, new event created. This is correct: these bookings span multiple independent time slots.

### Clear procedure used this session

The DB-only clear script (from HANDOFF) misses orphaned Graph events not tracked in DB. A full Graph page-and-delete was used instead:

```bash
ssh -i ~/.ssh/id_ed25519_coh amilia@10.24.28.13
cd /opt/amilia-sync
.venv/bin/python -c "
import sys; sys.path.insert(0, '.')
import sqlite3, requests, time
from amilia_calendar.config import Settings
from amilia_calendar.graph import auth as graph_auth
from amilia_calendar.graph.client import _headers, _GRAPH_BASE

settings = Settings.load()
token = graph_auth.get_access_token(settings)
mailbox = settings.target_mailbox

url = f'{_GRAPH_BASE}/users/{mailbox}/calendar/events?\$select=id&\$top=100'
ids = []
while url:
    resp = requests.get(url, headers=_headers(token), timeout=30)
    resp.raise_for_status()
    data = resp.json()
    ids.extend(e['id'] for e in data.get('value', []))
    url = data.get('@odata.nextLink')

print(f'Found {len(ids)} events in Graph calendar')
deleted = 0
for eid in ids:
    resp = requests.delete(f'{_GRAPH_BASE}/users/{mailbox}/calendar/events/{eid}',
                           headers=_headers(token), timeout=30)
    if resp.status_code == 429:
        time.sleep(int(resp.headers.get('Retry-After', 5)))
        resp = requests.delete(f'{_GRAPH_BASE}/users/{mailbox}/calendar/events/{eid}',
                               headers=_headers(token), timeout=30)
    if resp.status_code in (204, 404):
        deleted += 1
print(f'Deleted {deleted}')

conn = sqlite3.connect('data/sync_state.db')
conn.execute('DELETE FROM sync_events')
conn.execute('DELETE FROM sync_runs')
conn.commit(); conn.close()
print('DB cleared')
"
.venv/bin/python -m amilia_calendar.cli backfill
```

Use this script any time a full reset is needed — it catches orphaned events the DB-based script misses.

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
| Cron | `/etc/cron.d/amilia-sync`, every 15 min, log at `/opt/amilia-sync/logs/cron.log` |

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

If the calendar is ever manually cleared, the DB must also be cleared or events will never re-sync (they show as "unchanged" with stale Graph IDs).

**Always use the full Graph page-and-delete script** (see "Clear procedure used this session" above) rather than the DB-only clear — the DB-only approach misses orphaned Graph events that aren't tracked.

---

## Credential Notes

- `GRAPH_CLIENT_ID` = GUID from Entra Overview → **Application (client) ID**
- `GRAPH_CLIENT_SECRET` = the `h_H8Q~...` style **Value** from Certificates & Secrets (NOT the Secret ID GUID)
- Secret expires in ~24 months — set a calendar reminder

---

## Key Files

- `PLAN.md` — full architecture rationale
- `amilia_calendar/sync/keys.py` — composite key logic (see key format table above)
- `amilia_calendar/sync/differ.py` — three-way diff logic (handles re-activation and deleted events)
- `amilia_calendar/amilia/models.py` — Pydantic models (includes Registration + PersonInfo)
- `amilia_calendar/amilia/client.py` — `fetch_reservations` + `fetch_dropin_registrations`
- `amilia_calendar/graph/mapper.py` — Reservation → Graph event (categories, subject, body, showAs)
- `amilia_calendar/graph/client.py` — Graph CRUD + `ensure_categories()`
- `amilia_calendar/runner.py` — orchestration flow
- `.env.example` — all required config variables with comments
- `Kanban.md` in Obsidian vault (`/mnt/c/Users/bdouglas/ObsidianVaults/Brent/Work/Projects/Amilia API Calendar/Kanban.md`)
