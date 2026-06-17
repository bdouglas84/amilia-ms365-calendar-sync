"""Orchestration layer — coordinates Amilia fetch, diff, and Graph actions."""

import logging
from datetime import date, timedelta
import requests
from dateutil.relativedelta import relativedelta
from typing import Optional

from amilia_calendar.amilia.client import fetch_dropin_registrations, fetch_reservations
from amilia_calendar.amilia.models import Registration
from amilia_calendar.config import Settings
from amilia_calendar.graph import auth as graph_auth
from amilia_calendar.graph import client as graph_client
from amilia_calendar.graph.mapper import reservation_to_event
from amilia_calendar.state import db
from amilia_calendar.sync.differ import compute_diff
from amilia_calendar.sync.hasher import content_hash
from amilia_calendar.sync.keys import derive_composite_key

logger = logging.getLogger(__name__)


def _get_registration(reservation, dropin_registrations: dict) -> Optional[Registration]:
    """Return the drop-in Registration for an Activity reservation, or None."""
    if reservation.Type != "Activity" or not reservation.ReservationId:
        return None
    if not reservation.ReservationId.startswith("AC-"):
        return None
    try:
        occ_id = int(reservation.ReservationId[3:])
        return dropin_registrations.get(occ_id)
    except ValueError:
        return None


def _build_amilia_snapshot(settings, from_date, to_date, dropin_registrations: dict):
    """Fetch all Amilia reservations and return (reservation, key, hash) tuples.

    Activity-type reservations (drop-in slots) are only included when their
    OccurrenceId appears in `dropin_registrations`, filtering out empty slots.
    """
    items = []
    for res in fetch_reservations(settings, from_date, to_date, show_cancelled=True):
        if res.Type == "Activity" and res.ReservationId and res.ReservationId.startswith("AC-"):
            try:
                occ_id = int(res.ReservationId[3:])
            except ValueError:
                occ_id = None
            if occ_id not in dropin_registrations:
                logger.debug("Skipping unbooked Activity slot: %s", res.ReservationId)
                continue
        key = derive_composite_key(res, settings.event_timezone)
        c_hash = content_hash(res)
        items.append((res, key, c_hash))
    return items


def _load_db_state(conn, keys: set[str]) -> dict[str, dict]:
    """Load DB rows for the given composite keys."""
    state = {}
    for key in keys:
        row = db.get_event(conn, key)
        if row:
            state[key] = dict(row)
    return state


def run_sync(
    settings: Settings,
    mode: str,
    from_date: date,
    to_date: date,
    dry_run: bool = False,
) -> db.RunSummary:
    """Execute one sync pass (backfill or incremental).

    Returns a RunSummary with created/updated/deleted/skipped counts.
    """
    logger.info(
        "Starting %s%s | window: %s → %s",
        mode,
        " [DRY RUN]" if dry_run else "",
        from_date,
        to_date,
    )

    db.init_db(settings.db_path)
    summary = db.RunSummary()

    with db.get_conn(settings.db_path) as conn:
        run_id = db.start_run(
            conn,
            run_mode=mode,
            dry_run=dry_run,
            window_start=from_date.isoformat(),
            window_end=to_date.isoformat(),
        )

    try:
        # 1. Fetch Amilia snapshot (drop-in registrations drive Activity filtering)
        dropin_registrations = fetch_dropin_registrations(settings)
        amilia_items = _build_amilia_snapshot(settings, from_date, to_date, dropin_registrations)
        logger.info("Fetched %d items from Amilia", len(amilia_items))

        # 2. Load DB state for all keys seen in this window
        seen_keys = {key for _, key, _ in amilia_items}
        with db.get_conn(settings.db_path) as conn:
            db_state = _load_db_state(conn, seen_keys)

        # 3. Diff
        diff = compute_diff(amilia_items, db_state)
        logger.info(
            "Diff: +%d create / ~%d update / -%d delete / %d unchanged",
            len(diff.to_create),
            len(diff.to_update),
            len(diff.to_delete),
            diff.unchanged_count,
        )
        summary.skipped = diff.unchanged_count

        if dry_run:
            _log_dry_run(diff)
            summary.created = len(diff.to_create)
            summary.updated = len(diff.to_update)
            summary.deleted = len(diff.to_delete)
            with db.get_conn(settings.db_path) as conn:
                db.finish_run(conn, run_id, summary, status="success")
            return summary

        # 4. Acquire Graph token and ensure Outlook categories exist
        token = graph_auth.get_access_token(settings)
        graph_client.ensure_categories(token, settings.target_mailbox)

        # 5. Create new events
        for reservation in diff.to_create:
            key = derive_composite_key(reservation, settings.event_timezone)
            c_hash = content_hash(reservation)
            reg = _get_registration(reservation, dropin_registrations)
            event_body = reservation_to_event(reservation, key, settings.event_timezone, reg)
            try:
                graph_id = graph_client.create_event(token, settings.target_mailbox, event_body)
                with db.get_conn(settings.db_path) as conn:
                    existing = db.get_event(conn, key)
                    evt = db.SyncEvent(
                        composite_key=key,
                        reservation_type=reservation.Type,
                        amilia_source_id=None,
                        amilia_start=reservation.Start,
                        content_hash=c_hash,
                        graph_event_id=graph_id,
                        is_cancelled=reservation.IsCancelled,
                    )
                    if existing:
                        db.update_event(conn, evt)
                    else:
                        db.insert_event(conn, evt)
                summary.created += 1
            except Exception:
                logger.exception("Failed to create event for key %s", key)

        # 6. Update changed events
        for reservation, graph_id in diff.to_update:
            key = derive_composite_key(reservation, settings.event_timezone)
            c_hash = content_hash(reservation)
            reg = _get_registration(reservation, dropin_registrations)
            event_body = reservation_to_event(reservation, key, settings.event_timezone, reg)
            try:
                graph_client.update_event(token, settings.target_mailbox, graph_id, event_body)
                with db.get_conn(settings.db_path) as conn:
                    row = db.get_event(conn, key)
                    evt = db.SyncEvent(
                        composite_key=key,
                        reservation_type=reservation.Type,
                        amilia_source_id=row["amilia_source_id"] if row else None,
                        amilia_start=reservation.Start,
                        content_hash=c_hash,
                        graph_event_id=graph_id,
                        is_cancelled=reservation.IsCancelled,
                    )
                    db.update_event(conn, evt)
                summary.updated += 1
            except Exception:
                logger.exception("Failed to update event %s (key %s)", graph_id, key)

        # 7. Delete cancelled events
        for key, graph_id in diff.to_delete:
            try:
                graph_client.delete_event(token, settings.target_mailbox, graph_id)
            except requests.HTTPError as exc:
                if exc.response.status_code == 404:
                    logger.warning("Event %s already absent from Graph (404) — marking deleted in DB", graph_id)
                    with db.get_conn(settings.db_path) as conn:
                        db.mark_deleted_in_graph(conn, key)
                else:
                    logger.exception("Failed to delete event %s (key %s)", graph_id, key)
                continue
            except Exception:
                logger.exception("Failed to delete event %s (key %s)", graph_id, key)
                continue
            with db.get_conn(settings.db_path) as conn:
                db.mark_deleted_in_graph(conn, key)
            summary.deleted += 1

        with db.get_conn(settings.db_path) as conn:
            db.finish_run(conn, run_id, summary, status="success")

        logger.info(
            "%s complete: created=%d updated=%d deleted=%d skipped=%d",
            mode,
            summary.created,
            summary.updated,
            summary.deleted,
            summary.skipped,
        )

    except Exception as exc:
        logger.exception("Run failed: %s", exc)
        with db.get_conn(settings.db_path) as conn:
            db.finish_run(conn, run_id, summary, status="error", error_message=str(exc))
        raise

    return summary


def _log_dry_run(diff) -> None:
    for res in diff.to_create:
        logger.info("[DRY RUN] Would CREATE: %s @ %s", res.Title or res.Type, res.Start)
    for res, gid in diff.to_update:
        logger.info("[DRY RUN] Would UPDATE: %s (Graph ID: %s)", res.Title or res.Type, gid)
    for key, gid in diff.to_delete:
        logger.info("[DRY RUN] Would DELETE: key=%s (Graph ID: %s)", key, gid)
