<!-- generated-by: gsd-doc-writer -->
# Getting Started

This guide walks through everything needed to go from a fresh clone to a running sync.

---

## Prerequisites

Before proceeding, confirm the following are in place:

- **Python >= 3.12** — Check with `python3 --version`
- **An Amilia organization account** with a static bearer token obtainable from the Amilia admin portal <!-- VERIFY: exact location in Amilia admin portal for retrieving the static bearer token -->
- **An Entra ID app registration** in your Microsoft 365 tenant with `Calendars.ReadWrite` application permission granted for the target mailbox
- **Access to the target shared mailbox** (e.g., `facilities@yourdomain.com`) — the account does not need to be signed in; the app registration handles auth via client credentials

---

## Installation

1. Clone the repository:

    ```bash
    git clone <repo-url>
    cd AmiliaAPICalendar
    ```

2. Install runtime dependencies:

    ```bash
    pip install -r requirements.txt
    ```

    For development work (adds `pytest` and `ruff`):

    ```bash
    pip install -r requirements-dev.txt
    ```

3. Create the data and logs directories (they are created automatically on first run, but creating them now confirms write access):

    ```bash
    mkdir -p data logs
    ```

---

## Configuration

1. Copy the example env file:

    ```bash
    cp .env.example .env
    ```

2. Open `.env` and fill in all seven required values:

    | Variable | What to set |
    |---|---|
    | `AMILIA_ORG_ID` | Your Amilia organization slug (e.g., `your-amilia-org-slug`) |
    | `AMILIA_BEARER_TOKEN` | Static bearer token from the Amilia admin portal |
    | `AMILIA_ORIGIN_EMAIL` | Admin email sent as the `X-Amilia-Origin` request header |
    | `GRAPH_TENANT_ID` | Entra ID tenant GUID — found under Azure Active Directory > Overview |
    | `GRAPH_CLIENT_ID` | App registration client ID — found under App registrations > your app |
    | `GRAPH_CLIENT_SECRET` | Client secret — created under App registrations > your app > Certificates & secrets |
    | `TARGET_MAILBOX` | SMTP address of the shared mailbox (e.g., `facilities@yourdomain.com`) |

    The optional variables (`SYNC_WINDOW_MONTHS`, `SYNC_LOOKBACK_HOURS`, `DB_PATH`, `LOG_PATH`, `LOG_LEVEL`, `EVENT_TIMEZONE`) have working defaults and do not need to be changed for initial setup. See [CONFIGURATION.md](CONFIGURATION.md) for the full reference.

3. Verify configuration loads without error:

    ```bash
    python -m amilia_calendar.cli --help
    ```

    If any required variable is missing or empty, the application prints a descriptive error and exits — no silent failures.

---

## First Run

Run a dry-run backfill to confirm the configuration and API connections are working before writing any data:

```bash
python -m amilia_calendar.cli backfill --dry-run
```

This fetches reservations from Amilia and logs what it would create in the calendar without making any Graph API calls or database writes. A successful run ends with:

```
Done. created=0 updated=0 deleted=0 skipped=N
```

When the dry run looks correct, run the full backfill to populate the calendar:

```bash
python -m amilia_calendar.cli backfill
```

This writes all reservations within the sync window (`today` through `today + SYNC_WINDOW_MONTHS`) to the shared calendar and records each event in the SQLite state database.

---

## Common Setup Issues

**Configuration error on startup**

```
Configuration error: Required environment variable 'GRAPH_CLIENT_SECRET' is not set. Check your .env file.
```

The named variable is absent or empty in `.env`. Open `.env`, locate the variable, and provide a value. All seven required variables must be non-empty.

**`ModuleNotFoundError: No module named 'amilia_calendar'`**

Run the CLI with `python -m amilia_calendar.cli` (module mode) from the project root directory, not `python amilia_calendar/cli.py`. The working directory must be the repo root so Python finds the package.

**Graph API 401 / token errors**

Verify the Entra ID app registration has `Calendars.ReadWrite` set as an **Application permission** (not delegated) and that admin consent has been granted. Delegated permissions will not work with the client-credentials flow used here.

**No events appear in the calendar after backfill**

Check `./logs/amilia_sync.log` for per-event detail. Also confirm `TARGET_MAILBOX` is the SMTP address of a shared mailbox (not a user mailbox) and that the app registration has been granted access to it. <!-- VERIFY: whether Calendar.ReadWrite must be scoped to the specific mailbox or is granted tenant-wide -->

**`data/` or `logs/` directory errors**

The application creates these directories automatically, but if `DB_PATH` or `LOG_PATH` in `.env` point to a location the process cannot write to, it will fail. Use the defaults (`./data/sync_state.db` and `./logs/amilia_sync.log`) for the initial run.

---

## Next Steps

- [CONFIGURATION.md](CONFIGURATION.md) — Full reference for all environment variables, optional settings, and the token cache
- [ARCHITECTURE.md](ARCHITECTURE.md) — How the sync engine works: Amilia API client, diff engine, Graph mapper, and state database
- [DEVELOPMENT.md](../docs/DEVELOPMENT.md) — Code style, test suite, and contribution workflow
