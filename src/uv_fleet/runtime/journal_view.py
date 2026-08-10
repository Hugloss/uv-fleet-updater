from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from uv_fleet.core.capability_registry import fleet_supported_actions
from uv_fleet.core.errors import InvalidRequest, InvalidRunTransition, OperationNotFound, RunNotFound
from uv_fleet.core.models.operation import OperationReport
from uv_fleet.core.models.run import (
    FleetRunDetail,
    FleetRunEvent,
    FleetRunEventBatch,
    FleetRunHistoryItem,
    FleetRunHistoryPage,
    FleetRunState,
)
from uv_fleet.core.models.target import OperationTarget
from uv_fleet.core.run_projection import project_fleet_run
from uv_fleet.core.vocabulary import FleetRunEventType, OperationAction, ResultFreshness
from uv_fleet.runtime.journal_facts import (
    FleetOperationCommitted,
    JournalEntry,
    OperationCommitted,
    RunEventCommitted,
)
from uv_fleet.runtime.journal_projection_context import JournalProjectionContext


@dataclass(frozen=True, slots=True)
class CurrentOperation:
    report: OperationReport
    freshness: ResultFreshness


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
        raise RunNotFound(f"Unknown fleet run: {fleet_run_id}")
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
        raise InvalidRunTransition("Journal invariant violated: multiple active fleet runs")
    return active[0] if active else None


@dataclass(frozen=True, slots=True)
class JournalReadView:
    """Immutable read cut over one exact committed SQLite journal revision."""

    revision: int
    session_id: str
    _projection: JournalProjectionContext

    def operation(self, operation_id: str) -> OperationReport | None:
        report = self._projection.operation(operation_id)
        return report.model_copy(deep=True) if report is not None else None

    def require_operation(self, operation_id: str) -> OperationReport:
        report = self.operation(operation_id)
        if report is None:
            raise OperationNotFound(f"Unknown operation: {operation_id}")
        return report

    def current(
        self,
        repository: Path | str,
        action: OperationAction,
        target: OperationTarget | None = None,
    ) -> CurrentOperation | None:
        projected = self._projection.current(repository, action, target)
        if projected is None:
            return None
        report, freshness = projected
        return CurrentOperation(report=report.model_copy(deep=True), freshness=freshness)

    def current_actions(
        self,
        repository: Path | str,
        actions: tuple[OperationAction, ...],
    ) -> dict[OperationAction, CurrentOperation]:
        return {
            action: CurrentOperation(report=report.model_copy(deep=True), freshness=freshness)
            for action, (report, freshness) in self._projection.current_actions(
                repository,
                actions,
            ).items()
        }

    def history(
        self,
        repository: Path | str,
        *,
        action: OperationAction | None = None,
    ) -> list[OperationReport]:
        return [report.model_copy(deep=True) for report in self._projection.history(repository, action)]

    def run_detail(self, fleet_run_id: str) -> FleetRunDetail | None:
        detail = self._projection.detail(fleet_run_id)
        return detail.model_copy(deep=True) if detail is not None else None

    def active_run(self) -> FleetRunState | None:
        active = [state for state in self._projection.run_states_by_id.values() if not state.status.terminal]
        if len(active) > 1:
            raise InvalidRunTransition("Journal invariant violated: multiple active fleet runs")
        return active[0].model_copy(deep=True) if active else None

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
            for state in self._projection.run_states_by_id.values()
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
            raise InvalidRequest("Fleet run history limit must be between 1 and 100")
        candidates = [
            (revision, run_id)
            for revision, run_id in reversed(self._projection.queued_revisions)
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
        state = self._projection.state(fleet_run_id)
        if state is None:
            raise RunNotFound(f"Unknown fleet run: {fleet_run_id}")
        return state.model_copy(deep=True)

    def run_events(self, fleet_run_id: str, after: int = 0) -> FleetRunEventBatch:
        run_events = self._projection.events(fleet_run_id)
        state = self._projection.state(fleet_run_id)
        if run_events is None or state is None:
            raise RunNotFound(f"Unknown fleet run: {fleet_run_id}")
        selected = [event.model_copy(deep=True) for event in run_events if event.sequence > after]
        return FleetRunEventBatch(
            run=state.model_copy(deep=True),
            events=selected,
            next_sequence=run_events[-1].sequence,
        )
