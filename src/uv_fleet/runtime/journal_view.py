from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from uv_fleet.core.capabilities import fleet_supported_actions
from uv_fleet.core.identity import repository_id
from uv_fleet.core.models.enums import FleetRunEventType, OperationAction, ResultFreshness
from uv_fleet.core.models.operation import OperationReport
from uv_fleet.core.models.target import OperationTarget
from uv_fleet.core.models.run import (
    FleetRunDetail,
    FleetRunEvent,
    FleetRunEventBatch,
    FleetRunHistoryItem,
    FleetRunHistoryPage,
    FleetRunState,
)
from uv_fleet.core.result_lifecycle import result_freshness
from uv_fleet.core.run_projection import completed_operation_ids, project_fleet_run


@dataclass(frozen=True, slots=True)
class CurrentOperation:
    report: OperationReport
    freshness: ResultFreshness


@dataclass(frozen=True, slots=True)
class OperationCommitted:
    revision: int
    session_id: str
    report: OperationReport


@dataclass(frozen=True, slots=True)
class RunEventCommitted:
    revision: int
    session_id: str
    event: FleetRunEvent


@dataclass(frozen=True, slots=True)
class FleetOperationCommitted:
    """One atomic durable fact: operation report + accepting completion event."""

    revision: int
    session_id: str
    report: OperationReport
    event: FleetRunEvent


JournalEntry = OperationCommitted | RunEventCommitted | FleetOperationCommitted


def operation_entries(entries: Sequence[JournalEntry]) -> list[OperationCommitted | FleetOperationCommitted]:
    return [
        entry
        for entry in entries
        if isinstance(entry, (OperationCommitted, FleetOperationCommitted))
    ]


def operations(entries: Sequence[JournalEntry]) -> list[OperationReport]:
    return [entry.report for entry in operation_entries(entries)]


def operation(entries: Sequence[JournalEntry], operation_id: str) -> OperationReport | None:
    return next(
        (
            entry.report
            for entry in reversed(operation_entries(entries))
            if entry.report.provenance.operation_id == operation_id
        ),
        None,
    )


def events(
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
        raise KeyError(f"Unknown fleet run: {fleet_run_id}")
    return result


def project(entries: Sequence[JournalEntry], run_events: list[FleetRunEvent]) -> FleetRunState:
    return project_fleet_run(run_events, lambda operation_id: operation(entries, operation_id))


def run_states(entries: Sequence[JournalEntry]) -> list[FleetRunState]:
    run_ids = [
        entry.event.fleet_run_id
        for entry in entries
        if isinstance(entry, RunEventCommitted)
        and entry.event.event_type is FleetRunEventType.RUN_QUEUED
    ]
    return [project(entries, events(entries, run_id)) for run_id in run_ids]


def active_run_state(entries: Sequence[JournalEntry]) -> FleetRunState | None:
    active = [state for state in run_states(entries) if not state.status.terminal]
    if len(active) > 1:
        raise RuntimeError("Journal invariant violated: multiple active fleet runs")
    return active[0] if active else None


def queued_run_revisions(entries: Sequence[JournalEntry]) -> list[tuple[int, str]]:
    """Return immutable run creation revisions in journal order."""
    return [
        (entry.revision, entry.event.fleet_run_id)
        for entry in entries
        if isinstance(entry, RunEventCommitted)
        and entry.event.event_type is FleetRunEventType.RUN_QUEUED
    ]


@dataclass(frozen=True, slots=True)
class JournalReadView:
    """Immutable read cut over one exact committed SQLite journal revision."""

    revision: int
    session_id: str
    _entries: tuple[JournalEntry, ...]

    def operation(self, operation_id: str) -> OperationReport | None:
        report = operation(self._entries, operation_id)
        return report.model_copy(deep=True) if report is not None else None

    def require_operation(self, operation_id: str) -> OperationReport:
        report = self.operation(operation_id)
        if report is None:
            raise KeyError(f"Unknown operation: {operation_id}")
        return report

    def current(
        self,
        repository: Path | str,
        action: OperationAction,
        target: OperationTarget | None = None,
    ) -> CurrentOperation | None:
        repository_key = repository_id(repository)
        timeline = [
            entry
            for entry in operation_entries(self._entries)
            if entry.report.repository.repository_id == repository_key
        ]
        index = next(
            (
                index
                for index in range(len(timeline) - 1, -1, -1)
                if timeline[index].report.action is action
                and (target is None or timeline[index].report.target == target)
            ),
            None,
        )
        if index is None:
            return None
        entry = timeline[index]
        later_actions = [item.report.action for item in timeline[index + 1 :]]
        freshness = result_freshness(action, later_actions)
        if entry.session_id != self.session_id:
            freshness = ResultFreshness.STALE
        return CurrentOperation(report=entry.report.model_copy(deep=True), freshness=freshness)

    def history(
        self,
        repository: Path | str,
        *,
        action: OperationAction | None = None,
    ) -> list[OperationReport]:
        repository_key = repository_id(repository)
        return [
            entry.report.model_copy(deep=True)
            for entry in operation_entries(self._entries)
            if entry.report.repository.repository_id == repository_key
            and (action is None or entry.report.action is action)
        ]

    def run_detail(self, fleet_run_id: str) -> FleetRunDetail | None:
        run_events = events(self._entries, fleet_run_id, required=False)
        if not run_events:
            return None
        state = project(self._entries, run_events)
        reports = [self.require_operation(item) for item in completed_operation_ids(run_events)]
        return FleetRunDetail(run=state, operations=reports)

    def active_run(self) -> FleetRunState | None:
        state = active_run_state(self._entries)
        return state.model_copy(deep=True) if state is not None else None

    def active_run_detail(self) -> FleetRunDetail | None:
        state = self.active_run()
        return self.run_detail(state.fleet_run_id) if state is not None else None

    def latest_run_detail(
        self,
        action: OperationAction,
        target: OperationTarget | None = None,
    ) -> FleetRunDetail | None:
        matches = [
            state
            for state in run_states(self._entries)
            if state.action is action and (target is None or state.target == target)
        ]
        state = max(matches, key=lambda item: item.accepted_at, default=None)
        return self.run_detail(state.fleet_run_id) if state is not None else None

    def latest_run_details(self) -> list[FleetRunDetail]:
        return [
            detail
            for action in OperationAction
            if action in fleet_supported_actions()
            for detail in [self.latest_run_detail(action)]
            if detail is not None
        ]

    def run_history(
        self,
        *,
        limit: int = 20,
        before_revision: int | None = None,
    ) -> FleetRunHistoryPage:
        if limit < 1 or limit > 100:
            raise ValueError("Fleet run history limit must be between 1 and 100")
        candidates = [
            (revision, run_id)
            for revision, run_id in reversed(queued_run_revisions(self._entries))
            if before_revision is None or revision < before_revision
        ]
        page = candidates[: limit + 1]
        has_more = len(page) > limit
        selected = page[:limit]
        items = [
            FleetRunHistoryItem(
                queued_revision=revision,
                run=self._required_run_state(run_id),
            )
            for revision, run_id in selected
        ]
        return FleetRunHistoryPage(
            journal_revision=self.revision,
            items=items,
            next_before_revision=items[-1].queued_revision if has_more and items else None,
        )

    def _required_run_state(self, fleet_run_id: str) -> FleetRunState:
        return project(self._entries, events(self._entries, fleet_run_id))

    def run_events(self, fleet_run_id: str, after: int = 0) -> FleetRunEventBatch:
        run_events = events(self._entries, fleet_run_id)
        state = project(self._entries, run_events)
        selected = [event.model_copy(deep=True) for event in run_events if event.sequence > after]
        return FleetRunEventBatch(run=state, events=selected, next_sequence=run_events[-1].sequence)
