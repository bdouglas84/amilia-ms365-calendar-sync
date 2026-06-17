# Handoff Document — Amilia API Calendar Sync
Date: 2026-06-17 (updated end of session 5)

Use this document to resume work in a fresh Claude Code session.

---

## What This Project Is

A Python CLI tool that syncs Amilia facility reservation data into the shared `rentals@hurricanewv.gov` Microsoft 365 calendar. One-way only — reads from Amilia, writes to Graph. Staff see facility bookings in Outlook without logging into Amilia.

---

## Current State

**Fully operational. Full 12-month backfill complete (184 events). Visually verified in Outlook. Cron not yet configured.**

- Code: `~/work/AmiliaAPICalendar/` (WSL2) and `/opt/amilia-sync/` (VM)
- GitHub: `COH-Developer/AmiliaAPICalendar` (private)
- 30 unit tests passing
- `.env` on VM has all credentials filled in
- VM: `10.24.28.13`, SSH as `amilia@` using `~/.ssh/id_ed25519_coh`
- SSH as `admin_cohit@` for sudo tasks (requires interactive password)
- Git push requires: `GIT_SSH_COMMAND="ssh -i ~/.ssh/id_ed25519_coh" git push`
- DB: `/opt/amilia-sync/data/sync_state.db` (184 live events with valid Graph IDs)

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

---

## What Was Done Session 5 (2026-06-17)

- **Category preset numbers corrected** — Prior run used wrong Graph API enum values. Corrected: Teal=preset5, Blue=preset7, DarkBlue=preset22. `ensure_categories()` now PATCHes wrong-color categories on the mailbox automatically.
- **Shelter rentals forced to all-day** — Shelter bookings (e.g. 7–10am) now display as full-day banner events. `isAllDay` is forced true whenever `category == "Shelter Rental"`, regardless of Amilia's AllDay flag.
- **All-day end date bug fixed** — When forcing a non-AllDay reservation to all-day, start and end were the same date (zero duration → Graph 400). Now ensures `end_date >= start_date + 1 day`.
- **Shelter 3 category bug fixed** — "Shelter 3 - Upper Baseball Fields" contains "Field" in the location name, causing it to categorize as Field Rental. Fixed by checking Shelter before Field in `_category()`.
- **showAs=free on all events** — Graph defaults all-day events to `showAs=busy`, which shades the entire day column in Outlook. Set `showAs="free"` on all events so the column is clean.
- **Stale DB issue identified** — The DB had 189 rows with Graph IDs from a manually-deleted test run (all 404s). Cleared DB and re-ran full backfill. Going forward: if the calendar is ever manually cleared, the DB must also be cleared before re-running backfill.
- **Colors confirmed working** — First appeared broken in Outlook Desktop due to category list caching. Closing and reopening Outlook resolved it. OWA shows colors immediately without caching issues.
- **Full backfill complete** — 184 events created across the 12-month window (today → June 2027).

---

## Remaining Steps

1. **Configure cron** — requires `admin_cohit` sudo interactively. Create `/etc/cron.d/amilia-sync`:
```
*/15 * * * * amilia /opt/amilia-sync/.venv/bin/python -m amilia_calendar.cli sync >> /opt/amilia-sync/logs/cron.log 2>&1
```
2. **Verify mailbox timezone** — confirm `rentals@hurricanewv.gov` calendar is set to Eastern time in Exchange
3. **Monitor first 3–5 sync runs** — check logs and calendar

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

If the calendar is ever manually cleared (e.g. for testing), the DB must also be cleared or events will never re-sync (they show as "unchanged" with stale Graph IDs):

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

---

## Credential Notes

- `GRAPH_CLIENT_ID` = GUID from Entra Overview → **Application (client) ID**
- `GRAPH_CLIENT_SECRET` = the `h_H8Q~...` style **Value** from Certificates & Secrets (NOT the Secret ID GUID)
- Secret expires in ~24 months — set a calendar reminder

---

## Key Files

- `PLAN.md` — full architecture rationale
- `amilia_calendar/sync/keys.py` — composite key logic
- `amilia_calendar/amilia/models.py` — Pydantic models (includes Registration + PersonInfo)
- `amilia_calendar/amilia/client.py` — `fetch_reservations` + `fetch_dropin_registrations`
- `amilia_calendar/graph/mapper.py` — Reservation → Graph event (categories, subject, body, showAs)
- `amilia_calendar/graph/client.py` — Graph CRUD + `ensure_categories()`
- `amilia_calendar/runner.py` — orchestration flow
- `.env.example` — all required config variables with comments
- `Kanban.md` in Obsidian vault (`/mnt/c/Users/bdouglas/ObsidianVaults/Brent/Work/Projects/Amilia API Calendar/Kanban.md`)
