"""Three-way diff between the Amilia snapshot and the local DB state.

Pure function — no I/O, no DB calls, no Graph calls. Fully testable with
fixture data. The runner is responsible for acting on the returned lists.

Logic:
  - Amilia key NOT in DB                          → to_create
  - Amilia key IN DB, hash changed                → to_update
  - Amilia key IN DB, IsCancelled=True, not yet
    deleted from Graph                            → to_delete
  - Amilia key IN DB, hash unchanged, not
    cancelled                                     → unchanged (skipped)

We intentionally do NOT delete Graph events that are absent from the current
Amilia window but still in the DB. Those may simply fall outside the query
window. Deletions are driven by explicit IsCancelled=True from Amilia
(made possible by using showCancelled=true on all fetches).
"""

from dataclasses import dataclass
from typing import Optional

from amilia_calendar.amilia.models import Reservation


@dataclass
class DiffResult:
    to_create: list[Reservation]
    to_update: list[tuple[Reservation, str]]  # (reservation, graph_event_id)
    to_delete: list[tuple[str, str]]           # (composite_key, graph_event_id)
    unchanged_count: int


def compute_diff(
    amilia_items: list[tuple[Reservation, str, str]],  # (reservation, composite_key, content_hash)
    db_state: dict[str, dict],  # composite_key → {graph_event_id, content_hash, is_cancelled, is_deleted_in_graph}
) -> DiffResult:
    """Compute the set of create/update/delete actions needed.

    Args:
        amilia_items: List of (Reservation, composite_key, content_hash) tuples
                      representing the current Amilia state for the window.
        db_state:     Dict keyed by composite_key with DB row data.

    Returns:
        DiffResult with four categorized action lists.
    """
    to_create: list[Reservation] = []
    to_update: list[tuple[Reservation, str]] = []
    to_delete: list[tuple[str, str]] = []
    unchanged_count = 0

    for reservation, composite_key, c_hash in amilia_items:
        row = db_state.get(composite_key)

        if row is None:
            # New reservation not yet in DB
            if not reservation.IsCancelled:
                to_create.append(reservation)
            # If it's already cancelled and we've never seen it, skip entirely
            continue

        # Reservation exists in DB
        if reservation.IsCancelled and not row.get("is_deleted_in_graph"):
            graph_event_id = row.get("graph_event_id")
            if graph_event_id:
                to_delete.append((composite_key, graph_event_id))
            # If graph_event_id is None, we never created the Graph event — nothing to delete
            continue

        if not reservation.IsCancelled:
            already_deleted = row.get("is_deleted_in_graph")
            if already_deleted:
                # Event was deleted from Graph (e.g. prior cancellation that was later reversed).
                # Re-create it — the old graph_event_id is dead.
                to_create.append(reservation)
                continue
            if c_hash != row.get("content_hash"):
                graph_event_id = row.get("graph_event_id")
                if graph_event_id:
                    to_update.append((reservation, graph_event_id))
                else:
                    # Never successfully created — treat as new
                    to_create.append(reservation)
            else:
                unchanged_count += 1

    return DiffResult(
        to_create=to_create,
        to_update=to_update,
        to_delete=to_delete,
        unchanged_count=unchanged_count,
    )
