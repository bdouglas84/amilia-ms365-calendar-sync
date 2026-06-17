<!-- generated-by: gsd-doc-writer -->
# Development

## Local Setup

These steps set up the project for active development (includes dev-only tools like pytest and ruff).

1. Clone the repository and enter the project directory:

```bash
git clone <repo-url>
cd AmiliaAPICalendar
```

2. Create and activate a virtual environment (Python 3.12 required):

```bash
python3.12 -m venv .venv
source .venv/bin/activate
```

3. Install all dependencies, including dev tools:

```bash
pip install -r requirements-dev.txt
```

4. Copy `.env.example` to `.env` and fill in all required values:

```bash
cp .env.example .env
```

At minimum, the following variables must be set before the CLI will start — the process exits immediately with a descriptive error if any are missing:

- `AMILIA_ORG_ID`, `AMILIA_BEARER_TOKEN`, `AMILIA_ORIGIN_EMAIL`
- `GRAPH_TENANT_ID`, `GRAPH_CLIENT_ID`, `GRAPH_CLIENT_SECRET`, `TARGET_MAILBOX`

5. Create the `data/` and `logs/` directories (the app creates them on first run, but creating them manually avoids a permissions surprise):

```bash
mkdir -p data logs
```

## Build Commands

This project has no build step — it runs directly from source. There is no `Makefile` or `package.json`; all commands are invoked via Python directly.

| Command | Description |
|---|---|
| `python -m amilia_calendar.cli backfill` | One-time full backfill of reservations into the calendar |
| `python -m amilia_calendar.cli backfill --from YYYY-MM-DD --to YYYY-MM-DD` | Backfill a specific date range |
| `python -m amilia_calendar.cli backfill --dry-run` | Show planned actions without making any API calls |
| `python -m amilia_calendar.cli sync` | Incremental sync (intended for cron) |
| `python -m amilia_calendar.cli sync --dry-run` | Preview incremental sync without making changes |
| `python -m pytest` | Run the full test suite |
| `python -m pytest tests/test_differ.py` | Run a single test file |
| `python -m pytest -v` | Run tests with verbose output |
| `ruff check .` | Lint all source files |
| `ruff check . --fix` | Lint and auto-fix safe issues |
| `ruff format .` | Format all source files |
| `ruff format . --check` | Check formatting without making changes |

## Code Style

**Linter and formatter: [Ruff](https://docs.astral.sh/ruff/) v0.9.1**

Config file: none — Ruff uses its defaults. Config can be added to a `pyproject.toml` or `ruff.toml` if project-specific rules are needed in the future.

- Run `ruff check .` before committing. Fix any reported issues.
- Run `ruff format .` to auto-format. The formatter is non-negotiable — do not manually adjust whitespace that Ruff would change.
- There is no CI pipeline enforcing these checks currently. Run them manually before any commit.

**Type annotations:** All new functions and methods should include type annotations. Existing code uses Python 3.12 style annotations (no `from __future__ import annotations` required).

**Pydantic models:** External API response shapes (Amilia reservation payloads) are validated via Pydantic v2 models in `amilia_calendar/amilia/models.py`. New API response fields should be modeled there, not parsed ad hoc.

## Branch Conventions

No formal branch naming convention is documented. This is a single-developer internal tool. The main branch is `main`.

Suggested practice (not enforced): use short descriptive branch names for any feature or fix work, e.g., `fix/delete-404-handling` or `feat/cron-wrapper`.

## PR Process

No GitHub Actions CI pipeline or pull request template is configured. Changes are committed directly to `main` or via short-lived feature branches at the developer's discretion.

Before merging any change:

- Run `ruff check .` and `ruff format . --check` — fix any failures.
- Run `python -m pytest` — all tests must pass.
- If the change touches the Amilia client or Graph client, verify against a live `--dry-run` call to confirm the API integration still works end to end.
- Update `docs/HANDOFF.md` if the session includes decisions, bugs found, or state changes relevant to future sessions.
