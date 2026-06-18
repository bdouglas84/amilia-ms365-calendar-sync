<!-- generated-by: gsd-doc-writer -->
# Configuration

All configuration is loaded from a `.env` file in the project root via `python-dotenv`. Copy `.env.example` to `.env` and fill in the values before running any command.

```bash
cp .env.example .env
```

The application validates all required variables at startup and exits with a descriptive error message if any are missing — no silent failures.

---

## Environment Variables

| Variable | Required | Default | Description |
|---|---|---|---|
| `AMILIA_ORG_ID` | **Required** | — | Amilia organization slug used in all API paths (e.g., `your-amilia-org-slug`) |
| `AMILIA_BEARER_TOKEN` | **Required** | — | Static bearer token for Amilia API authentication |
| `AMILIA_ORIGIN_EMAIL` | **Required** | — | Admin email sent as `X-Amilia-Origin` header on every API request |
| `GRAPH_TENANT_ID` | **Required** | — | Azure Entra ID tenant GUID for the M365 organization |
| `GRAPH_CLIENT_ID` | **Required** | — | Client ID of the Entra ID app registration used for Graph API access |
| `GRAPH_CLIENT_SECRET` | **Required** | — | Client secret for the app registration (rotate on expiry) |
| `TARGET_MAILBOX` | **Required** | — | SMTP address of the shared mailbox whose calendar receives sync events (e.g., `facilities@yourdomain.com`) |
| `SYNC_WINDOW_MONTHS` | Optional | `12` | How many months ahead of today the sync window extends |
| `SYNC_LOOKBACK_HOURS` | Optional | `4` | How far back (in hours) the incremental `sync` command looks for late-arriving changes |
| `DB_PATH` | Optional | `./data/sync_state.db` | Path to the SQLite state database |
| `LOG_PATH` | Optional | `./logs/amilia_sync.log` | Path to the rotating log file |
| `LOG_LEVEL` | Optional | `INFO` | Python logging level: `DEBUG`, `INFO`, `WARNING`, `ERROR` |
| `EVENT_TIMEZONE` | Optional | `America/New_York` | IANA timezone applied when Amilia returns naive (timezone-unaware) timestamps |

---

## Required Variables Detail

If any of the seven required variables are absent or empty, the application raises a `ValueError` at startup and exits before making any API calls:

```
Configuration error: Required environment variable 'GRAPH_CLIENT_SECRET' is not set. Check your .env file.
```

### Amilia credentials

- **`AMILIA_ORG_ID`** — The organization identifier portion of Amilia API URLs. Appears in every request path as `/org/{AMILIA_ORG_ID}/`.
- **`AMILIA_BEARER_TOKEN`** — Static token; not OAuth-based. Obtain from the Amilia admin portal. <!-- VERIFY: exact location in Amilia admin portal for retrieving the bearer token -->
- **`AMILIA_ORIGIN_EMAIL`** — Sent as the `X-Amilia-Origin` request header. Amilia uses this for audit/tracing purposes.

### Microsoft Graph credentials

These three variables configure the MSAL client-credentials OAuth flow used to authenticate against Microsoft Graph. All three must come from the same Entra ID app registration.

- **`GRAPH_TENANT_ID`** — Found in the Entra ID portal under **Azure Active Directory > Overview > Tenant ID**.
- **`GRAPH_CLIENT_ID`** — Found under **App registrations > {your app} > Application (client) ID**.
- **`GRAPH_CLIENT_SECRET`** — Created under **App registrations > {your app} > Certificates & secrets**. <!-- VERIFY: confirm required Graph API permissions (Calendars.ReadWrite) are granted to this app registration -->

### Target mailbox

- **`TARGET_MAILBOX`** — The shared mailbox calendar that receives all synced events. The app registration must have `Calendars.ReadWrite` permission scoped to this mailbox. <!-- VERIFY: whether a specific application permission scope restriction is applied in Entra ID, or if Calendars.ReadWrite is granted tenant-wide -->

---

## Optional Variables Detail

### Sync window behavior

`SYNC_WINDOW_MONTHS` and `SYNC_LOOKBACK_HOURS` control the date range passed to both the Amilia API and Graph API on each run:

- **`backfill` mode** — Fetches from a given start date to `today + SYNC_WINDOW_MONTHS`. Overridable per-run with `--from` and `--to` flags.
- **`sync` mode (incremental)** — Fetches from `today - SYNC_LOOKBACK_HOURS` to `today + SYNC_WINDOW_MONTHS`. The lookback catches reservations that were modified shortly before the cron job ran.

### State database

`DB_PATH` points to the SQLite file that tracks every synced event. The database contains two tables:

- `sync_events` — Maps each Amilia reservation to its Graph calendar event ID and a content hash used for change detection.
- `sync_runs` — Audit log of every sync run with created/updated/deleted/skipped counts.

Parent directories are created automatically if they do not exist.

### Logging

`LOG_PATH` receives a rotating log file (5 MB max, 7 backup files). Logs are also written to stdout simultaneously. The format is:

```
2026-06-17T10:30:00 INFO     amilia_calendar.runner Sync started (mode=sync)
```

Setting `LOG_LEVEL=DEBUG` enables verbose output including per-page Amilia API fetch details and Graph token cache hits.

### Event timezone

`EVENT_TIMEZONE` is applied only when Amilia returns timestamps without timezone information. Set to any valid IANA timezone string (e.g., `America/New_York`, `America/Chicago`). If Amilia timestamps already include UTC offset or `Z` suffix, this variable has no effect.

---

## Token Cache

The Graph OAuth token is cached in `.msal_token_cache.json` in the working directory. MSAL refreshes the token automatically before expiry. This file contains sensitive credential data — ensure it is not committed to version control and is readable only by the process owner.

The `.gitignore` should exclude this file. <!-- VERIFY: confirm .msal_token_cache.json is present in .gitignore -->

---

## Per-Environment Configuration

There are no `.env.development` or `.env.production` files in this project. Environment differentiation is handled by maintaining separate `.env` files per deployment context (e.g., a local `.env` for development runs and a cron-managed `.env` on the production host).

For cron-based deployment, the recommended approach is to specify the working directory explicitly so the `.env` file is resolved from the correct location:

```bash
# Example crontab entry
*/30 * * * * cd /path/to/amilia-ms365-calendar-sync && PYTHONPATH=. python -m amilia_calendar.cli sync >> /dev/null 2>&1
```

<!-- VERIFY: confirm actual cron schedule and working directory path used in production -->
