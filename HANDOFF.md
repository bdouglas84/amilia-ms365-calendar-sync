# Handoff Document — Amilia API Calendar Sync
Date: 2026-06-16 (updated end of session 4)

Use this document to resume work in a fresh Claude Code session.

---

## What This Project Is

A Python CLI tool that syncs Amilia facility reservation data into the shared `rentals@hurricanewv.gov` Microsoft 365 calendar. One-way only — reads from Amilia, writes to Graph. Staff see facility bookings in Outlook without logging into Amilia.

---

## Current State

**Fully operational. Events syncing, color-coded, with participant info. Cron not yet configured.**

- Code: `~/work/AmiliaAPICalendar/` (WSL2) and `/opt/amilia-sync/` (VM)
- GitHub: `COH-Developer/AmiliaAPICalendar` (private)
- 30 unit tests passing
- `.env` on VM has all credentials filled in
- VM: `10.24.28.13`, SSH as `amilia@` using `~/.ssh/id_ed25519_coh`
- SSH as `admin_cohit@` for sudo tasks (requires interactive password)
- Git push requires: `GIT_SSH_COMMAND="ssh -i ~/.ssh/id_ed25519_coh" git push`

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

## What Was Done Session 4 (2026-06-16)

- **Graph 403 resolved** — ApplicationAccessPolicy cache cleared overnight, calendar writes now working
- **Drop-in filter implemented** — Private Party sprayground slots only sync when someone has booked them. Uses `/registrations` endpoint (OccurrenceId matches the numeric part of AC-* reservation IDs). Unbooked slots are silently skipped.
- **Event color-coding** — Outlook master categories auto-created on first sync run:
  - `Field Rental` → Red (location name contains "Field")
  - `Shelter Rental` → Teal (location name contains "Shelter") — Outlook has no Cyan, Teal is closest
  - `Private Party` → Blue (Activity type)
  - `Complex Rental` → DarkBlue (entire complex bookings — Putnam County Bank Sports Complex)
  - Color is driven by **Location name**, not reservation Type, so online and staff bookings categorize correctly
- **Participant info in events**:
  - FacilityBooking subject now shows client name instead of generic "Facility Booking"
  - Private Party events show registrant name, email, and phone (phone only available from registrations endpoint)
  - Other types show name + email where available
- **All-day event fix** — Graph requires midnight in a named Windows timezone for all-day events. Fixed to send `T00:00:00` with `"Eastern Standard Time"` instead of UTC offset.
- **Workflow note:** Dev work happens locally in WSL, commit + push, VM does `git pull`. Git push needs `GIT_SSH_COMMAND="ssh -i ~/.ssh/id_ed25519_coh"`.

---

## Remaining Steps

1. **Run full backfill** — delete any test events first, then:
```bash
ssh -i ~/.ssh/id_ed25519_coh amilia@10.24.28.13
cd /opt/amilia-sync
.venv/bin/python -m amilia_calendar.cli backfill
```
2. **Configure cron** — requires `admin_cohit` sudo interactively. Create `/etc/cron.d/amilia-sync`:
```
*/15 * * * * amilia /opt/amilia-sync/.venv/bin/python -m amilia_calendar.cli sync >> /opt/amilia-sync/logs/cron.log 2>&1
```
3. **Verify mailbox timezone** — confirm `rentals@hurricanewv.gov` calendar is set to Eastern time in Exchange
4. **Monitor first 3–5 sync runs** — check logs and calendar

---

## Event Category Logic (Location-Based)

| Category | Color | Trigger |
|---|---|---|
| Field Rental | Red | `"Field"` in Location.Name |
| Shelter Rental | Teal | `"Shelter"` in Location.Name |
| Private Party | Blue | `Type == "Activity"` |
| Complex Rental | DarkBlue | Everything else (whole complex) |

---

## Drop-in Filter Logic

- Amilia serves Private Party sprayground slots daily regardless of booking status
- `/org/{id}/registrations` endpoint returns drop-in bookings with `DropIn.OccurrenceId`
- OccurrenceId matches the numeric suffix of the `AC-XXXXXXX` reservation ID
- Sync fetches registrations for the past 365 days and builds a `dict[OccurrenceId → Registration]`
- Activity reservations whose OccurrenceId is not in that dict are skipped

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
- `amilia_calendar/graph/mapper.py` — Reservation → Graph event (categories, subject, body)
- `amilia_calendar/graph/client.py` — Graph CRUD + `ensure_categories()`
- `amilia_calendar/runner.py` — orchestration flow
- `.env.example` — all required config variables with comments
- `Kanban.md` in Obsidian vault (`/mnt/c/Users/bdouglas/ObsidianVaults/Brent/Work/Projects/Amilia API Calendar/Kanban.md`)
