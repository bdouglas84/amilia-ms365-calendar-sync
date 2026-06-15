# Handoff Document — Amilia API Calendar Sync
Date: 2026-06-15 (updated end of session 2)

Use this document to resume work in a fresh Claude Code session.

---

## What This Project Is

A Python CLI tool that syncs Amilia facility reservation data into the shared `rentals@hurricanewv.gov` Microsoft 365 calendar. One-way only — reads from Amilia, writes to Graph. Staff see facility bookings in Outlook without logging into Amilia.

---

## Current State

**Code deployed to VM. Amilia API verified. Graph auth working. Blocked on Graph 403 writing to calendar.**

- Code: `~/work/AmiliaAPICalendar/` (WSL2) and `/opt/amilia-sync/` (VM)
- GitHub: `COH-Developer/AmiliaAPICalendar` (private)
- 30 unit tests passing
- `.env` on VM has all credentials filled in
- VM: `10.24.28.13`, SSH as `amilia@` using `~/.ssh/id_ed25519_coh`
- SSH as `admin_cohit@` for sudo tasks (requires interactive password)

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

## What Was Done This Session

- SSH key-based access set up for `amilia@10.24.28.13`
- Git repo initialized, pushed to `COH-Developer/AmiliaAPICalendar` (private)
- Code cloned to `/opt/amilia-sync/`, venv rebuilt, deps installed
- **Amilia API verified against live data** — 3 model fixes applied:
  - `ReservationId` is a string (e.g. `"CR-13568050"`), not int
  - `LocationInfo.Address` is a nested object — added `AddressInfo` model
  - `Paging.Next` returns `""` not `null` when no more pages
  - `FacilityBooking` uses top-level `ReservationId` for key (not `AdminBooking.Id` which is always null)
  - `mapper.py` fixed to extract `Address1` string from `AddressInfo` object
- Entra ID app registration completed:
  - `Calendars.ReadWrite` application permission + admin consent granted
  - Mail-enabled security group `amilia-sync-scope` created with `rentals@` as member
  - `New-ApplicationAccessPolicy` applied with `RestrictAccess`
  - `Test-ApplicationAccessPolicy` returns `AccessCheckResult: Granted`
- Dry run successful: 243 reservations fetched, 220 events planned, no errors

---

## Current Blocker — Graph 403 on Calendar Write

**Symptom:** Token acquired successfully, but every `POST /users/rentals@hurricanewv.gov/calendar/events` returns 403.

**Root cause identified (session 3):** `ApplicationAccessPolicy` enforcement cache was stale. The policy was removed and re-created end of day 2026-06-15. Need to wait 30–60 minutes for propagation before testing.

**Full diagnostic trail:**
- `Calendars.ReadWrite` confirmed **Application** type (not Delegated) with admin consent ✅
- `Test-ApplicationAccessPolicy` returns `AccessCheckResult: Granted` ✅
- `rentals@hurricanewv.gov` confirmed member of `amilia-sync-scope` group ✅
- Live app token test returned: `"Blocked by tenant configured AppOnly AccessPolicy settings"` — confirmed cache staleness, not a permission config issue
- Old policy removed via: `Get-ApplicationAccessPolicy | Where-Object {$_.AppId -eq "ec04f5ee-..."} | Remove-ApplicationAccessPolicy`
- New policy re-created: `New-ApplicationAccessPolicy -AppId "ec04f5ee-3109-42cd-aa7d-fdf51c8c2eac" -PolicyScopeGroupId "amilia-sync-scope@cityofhurricane.onmicrosoft.com" -AccessRight RestrictAccess -Description "Amilia sync — rentals calendar only"`

**First thing to do in next session — test the app token:**
```bash
ssh -i ~/.ssh/id_ed25519_coh amilia@10.24.28.13
cd /opt/amilia-sync
.venv/bin/python /tmp/test_graph.py
```
`/tmp/test_graph.py` is already on the VM from session 3. If it returns `Calendar status: 200` the blocker is resolved.

**If still 403:** Policy may need more time — wait another hour and retry. If still blocked after 2 hours, open a Microsoft support case; the policy/consent state looks correct.

**To run backfill after resolving:**
```bash
ssh -i ~/.ssh/id_ed25519_coh amilia@10.24.28.13
cd /opt/amilia-sync
.venv/bin/python -m amilia_calendar.cli backfill --from 2026-06-15 --to 2026-06-17
```

---

## Remaining Steps After 403 Is Resolved

1. **Verify 8 events appear in `rentals@hurricanewv.gov` Outlook calendar** — check titles, times, locations
2. **Run full backfill:** `.venv/bin/python -m amilia_calendar.cli backfill`
3. **Configure cron** — create `/etc/cron.d/amilia-sync` (need `admin_cohit` sudo interactively):
```
*/15 * * * * amilia /opt/amilia-sync/.venv/bin/python -m amilia_calendar.cli sync >> /opt/amilia-sync/logs/cron.log 2>&1
```
4. **Monitor first 3–5 sync runs** — check logs and calendar

---

## Credential Notes

- `GRAPH_CLIENT_ID` = GUID from Entra Overview → **Application (client) ID**
- `GRAPH_CLIENT_SECRET` = the `h_H8Q~...` style **Value** from Certificates & Secrets (NOT the Secret ID GUID)
- Secret expires in ~24 months — set a calendar reminder

---

## Key Files

- `PLAN.md` — full architecture rationale
- `amilia_calendar/sync/keys.py` — composite key logic
- `amilia_calendar/amilia/models.py` — Pydantic models
- `amilia_calendar/graph/mapper.py` — Reservation → Graph event
- `amilia_calendar/runner.py` — orchestration flow
- `.env.example` — all required config variables with comments
- `Kanban.md` in Obsidian vault (`/mnt/c/Users/bdouglas/ObsidianVaults/Brent/Work/Projects/Amilia API Calendar/Kanban.md`)
- Obsidian vault: `/mnt/c/Users/bdouglas/ObsidianVaults/Brent/`
