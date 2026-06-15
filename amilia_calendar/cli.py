"""CLI entrypoint for the Amilia → M365 calendar sync tool.

Usage:
    python -m amilia_calendar.cli backfill [--from YYYY-MM-DD] [--to YYYY-MM-DD] [--dry-run]
    python -m amilia_calendar.cli sync [--dry-run]
"""

import argparse
import logging
import sys
from datetime import date, timedelta

from dateutil.relativedelta import relativedelta

from amilia_calendar.config import Settings, configure_logging
from amilia_calendar import runner


def _parse_date(s: str) -> date:
    try:
        return date.fromisoformat(s)
    except ValueError:
        raise argparse.ArgumentTypeError(f"Invalid date {s!r} — use YYYY-MM-DD format")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Sync Amilia facility reservations to a Microsoft 365 shared calendar."
    )
    subparsers = parser.add_subparsers(dest="mode", required=True)

    # backfill
    bp = subparsers.add_parser("backfill", help="One-time full backfill of reservations")
    bp.add_argument(
        "--from",
        dest="from_date",
        type=_parse_date,
        default=None,
        help="Start date (default: today). Format: YYYY-MM-DD",
    )
    bp.add_argument(
        "--to",
        dest="to_date",
        type=_parse_date,
        default=None,
        help="End date (default: today + SYNC_WINDOW_MONTHS). Format: YYYY-MM-DD",
    )
    bp.add_argument("--dry-run", action="store_true", help="Log planned actions without making changes")

    # sync
    sp = subparsers.add_parser("sync", help="Incremental sync (intended for cron)")
    sp.add_argument("--dry-run", action="store_true", help="Log planned actions without making changes")

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    try:
        settings = Settings.load()
    except ValueError as exc:
        # Config errors before logging is set up — print to stderr and exit
        print(f"Configuration error: {exc}", file=sys.stderr)
        sys.exit(1)

    configure_logging(settings)
    log = logging.getLogger(__name__)

    today = date.today()

    if args.mode == "backfill":
        from_date = args.from_date or today
        to_date = args.to_date or (today + relativedelta(months=settings.sync_window_months))

    elif args.mode == "sync":
        from_date = today - timedelta(hours=settings.sync_lookback_hours)
        to_date = today + relativedelta(months=settings.sync_window_months)

    else:
        parser.print_help()
        sys.exit(1)

    try:
        summary = runner.run_sync(
            settings=settings,
            mode=args.mode,
            from_date=from_date,
            to_date=to_date,
            dry_run=args.dry_run,
        )
        print(
            f"Done. created={summary.created} updated={summary.updated} "
            f"deleted={summary.deleted} skipped={summary.skipped}"
        )
    except Exception as exc:
        log.error("Sync failed: %s", exc)
        sys.exit(1)


if __name__ == "__main__":
    main()
