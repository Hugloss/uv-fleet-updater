from __future__ import annotations

from collections.abc import Sequence

from uv_fleet.core.errors import InvalidRunTransition, RunNotFound
from uv_fleet.core.models.operation import OperationReport
from uv_fleet.core.models.run import FleetRunEvent, FleetRunState
from uv_fleet.core.run_projection import project_fleet_run
from uv_fleet.core.vocabulary import FleetRunEventType
from uv_fleet.runtime.journal_facts import (
    FleetOperationCommitted,
    JournalEntry,
    OperationCommitted,
    OperationFact,
    RunEventCommitted,
)


def operation_facts(entries: Sequence[JournalEntry]) -> list[OperationFact]:
    """Return operation-bearing facts for write-time validation/projection only."""
    return [
        entry
        for entry in entries
        if isinstance(entry, (OperationCommitted, FleetOperationCommitted))
    ]


def operation(entries: Sequence[JournalEntry], operation_id: str) -> OperationReport | None:
    return next(
        (
            entry.report
            for entry in reversed(operation_facts(entries))
            if entry.report.provenance.operation_id == operation_id
        ),
        None,
    )


def run_events(
    entries: Sequence[JournalEntry],
    fleet_run_id: str,
    *,
    required: bool = True,
) -> list[FleetRunEvent]:
    result = [
        entry.event
        for entry in entries
        if isinstance(entry, (RunEventCommitted, FleetOperationCommitted))
        and entry.event.fleet_run_id == fleet_run_id
    ]
    if required and not result:
        raise RunNotFound(f"Unknown fleet run: {fleet_run_id}")
    return result


def project_run(entries: Sequence[JournalEntry], events: list[FleetRunEvent]) -> FleetRunState:
    return project_fleet_run(events, lambda operation_id: operation(entries, operation_id))


def active_run(entries: Sequence[JournalEntry]) -> FleetRunState | None:
    run_ids = [
        entry.event.fleet_run_id
        for entry in entries
        if isinstance(entry, RunEventCommitted)
        and entry.event.event_type is FleetRunEventType.RUN_ADMITTED
    ]
    active = [
        state
        for run_id in run_ids
        for state in [project_run(entries, run_events(entries, run_id))]
        if not state.status.terminal
    ]
    if len(active) > 1:
        raise InvalidRunTransition("Journal invariant violated: multiple active fleet runs")
    return active[0] if active else None
