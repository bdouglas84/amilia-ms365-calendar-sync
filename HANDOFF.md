# Handoff Document — Amilia API Calendar Sync
Date: 2026-06-15

Use this document to resume work in a fresh Claude Code session.

---

## What This Project Is

A Python CLI tool that syncs Amilia facility reservation data into the shared `rentals@hurricanewv.gov` Microsoft 365 calendar. One-way only — reads from Amilia, writes to Graph. Staff see facility bookings in Outlook without logging into Amilia.

---

## Current State

**All code is written and tested. Nothing has been deployed yet.**

- Code lives at: `~/work/AmiliaAPICalendar/` on WSL2
- 30 unit tests passing (pytest)
- No `.env` file with real credentials exists yet
- No git remote configured yet
- No VM provisioned yet

---

## Repository Layout

```
AmiliaAPICalendar/
├── PLAN.md                        ← full architecture plan
├── .env.example                   ← copy to .env and fill in credentials
├── requirements.txt
├── requirements-dev.txt
├── amilia_calendar/
│   ├── config.py
│   ├── cli.py                     ← entrypoint: `python -m amilia_calendar.cli`
│   ├── runner.py
│   ├── amilia/client.py, models.py
│   ├── graph/auth.py, client.py, mapper.py
│   ├── state/db.py
│   └── sync/keys.py, hasher.py, differ.py
└── tests/
    ├── test_keys.py, test_hasher.py, test_differ.py
    └── fixtures/sample_reservations.json
```

---

## Credentials Needed (for .env)

| Variable | Where to get it |
|---|---|
| `AMILIA_BEARER_TOKEN` | Already have it — from Amilia API Management |
| `AMILIA_ORIGIN_EMAIL` | Your admin email (e.g. `bdouglas@hurricanewv.gov`) |
| `AMILIA_ORG_ID` | `cityofhurricane` (confirmed) |
| `GRAPH_TENANT_ID` | Entra ID admin center > Overview |
| `GRAPH_CLIENT_ID` | After creating app registration in Entra ID |
| `GRAPH_CLIENT_SECRET` | After creating client secret on the app registration |
| `TARGET_MAILBOX` | `rentals@hurricanewv.gov` |

---

## Next Steps (in order)

### Step 1 — Verify Amilia API response shape
Run this curl (with your real token) and inspect the raw JSON:
```bash
curl -s \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -H "X-Amilia-Origin: bdouglas@hurricanewv.gov" \
  "https://app.amilia.com/api/v3/en/org/cityofhurricane/reservations?perPage=20&showCancelled=true" \
  | python3 -m json.tool | less
```

Verify:
- [ ] What is the ID field inside `ClientReservation`? (assumed `Id` — may differ)
- [ ] Does `FacilityBooking` type have `AdminBooking.Id` populated? (assumed yes)
- [ ] Do `Start`/`End` have explicit offset (`-04:00`) or `Z` suffix? (code handles both, but confirm)
- [ ] Is `Paging.Next` a full URL you can call directly?

If any field names differ from assumptions, update `amilia_calendar/amilia/models.py` and `amilia_calendar/sync/keys.py`.

### Step 2 — Entra ID App Registration
In Entra ID admin center (`entra.microsoft.com`):
1. App registrations > New registration
   - Name: `Amilia Calendar Sync`
   - Supported account types: Single tenant
2. API permissions > Add > Microsoft Graph > Application permissions > `Calendars.ReadWrite`
3. Grant admin consent
4. Certificates & secrets > New client secret — note the value AND the expiry date
5. Note the Application (client) ID and Directory (tenant) ID from Overview

Then in Exchange Online PowerShell — **critical for security:**
```powershell
New-ApplicationAccessPolicy `
    -AppId <client-id-from-above> `
    -PolicyScopeGroupId rentals@hurricanewv.gov `
    -AccessRight RestrictAccess `
    -Description "Amilia sync — rentals calendar only"
```
Without this, the app has Calendars.ReadWrite on every mailbox in the tenant.

### Step 3 — Provision Linux VM on Hyper-V
- OS: Ubuntu Server 22.04 LTS
- Specs: 1 vCPU, 2 GB RAM, 20 GB dynamic VHDX
- Create a local service account `amilia` (not root)
- Ensure outbound internet access (needs to reach app.amilia.com and graph.microsoft.com)

### Step 4 — Initialize Git Repo and Push
```bash
cd ~/work/AmiliaAPICalendar
git init
git add .
git commit -m "Initial implementation — Amilia to M365 calendar sync"
# Add your remote and push
git remote add origin <your-repo-url>
git push -u origin main
```

### Step 5 — Deploy to VM
```bash
# On the VM
git clone <your-repo-url> /opt/amilia-sync
cd /opt/amilia-sync
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
nano .env   # fill in real values
```

### Step 6 — Backfill
```bash
# Dry run first — review planned actions in the log
.venv/bin/python -m amilia_calendar.cli backfill --dry-run

# If output looks correct, run for real
.venv/bin/python -m amilia_calendar.cli backfill
```
Check `rentals@hurricanewv.gov` in Outlook — verify events appear correctly.

### Step 7 — Configure Cron
Create `/etc/cron.d/amilia-sync`:
```
*/15 * * * * amilia /opt/amilia-sync/.venv/bin/python -m amilia_calendar.cli sync >> /opt/amilia-sync/logs/cron.log 2>&1
```

---

## Things to Watch For

| Issue | What to do |
|---|---|
| `ClientReservation` or `FacilityBooking` key errors | Inspect real API JSON, update models.py and keys.py |
| Graph 403 Forbidden | Check app registration permissions and access policy |
| Calendar events showing wrong time | Verify `rentals@` mailbox calendar timezone is set to Eastern in Exchange Online |
| Duplicate events after re-running backfill | Check that composite_key UNIQUE constraint is enforced — look at sync_events table |
| Cron not running | `sudo service cron status` — if not running, `sudo service cron start` |

---

## Key Files to Reference

- `PLAN.md` — full architecture rationale and open questions
- `amilia_calendar/sync/keys.py` — composite key logic (most critical module)
- `amilia_calendar/amilia/models.py` — Pydantic models (update if API shape differs)
- `amilia_calendar/runner.py` — orchestration flow
- `.env.example` — all required config variables with comments
