from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from uv_fleet.core.capability_registry import fleet_supported_actions
from uv_fleet.core.errors import InvalidRequest, InvalidRunTransition, OperationNotFound, RunNotFound
from uv_fleet.core.identity import repository_id
from uv_fleet.core.models.operation import OperationReport
from uv_fleet.core.models.run import (
    FleetRunDetail,
    FleetRunEventBatch,
    FleetRunHistoryItem,
    FleetRunHistoryPage,
    FleetRunState,
)
from uv_fleet.core.models.target import OperationTarget
from uv_fleet.core.vocabulary import OperationAction, ResultFreshness
from uv_fleet.runtime.journal_facts import JournalEntry
from uv_fleet.runtime.journal_index import JournalIndex


@dataclass(frozen=True, slots=True)
class CurrentOperation:
    report: OperationReport
    freshness: ResultFreshness


@dataclass(frozen=True, slots=True)
class JournalReadView:
    """Immutable indexed read cut over one exact, integrity-verified journal revision."""

    revision: int
    session_id: str
    _index: JournalIndex

    @classmethod
    def from_entries(
        cls,
        entries: tuple[JournalEntry, ...],
        session_id: str,
    ) -> "JournalReadView":
        return cls(
            revision=entries[-1].revision if entries else 0,
            session_id=session_id,
            _index=JournalIndex.build(entries),
        )

    def operation(self, operation_id: str) -> OperationReport | None:
        report = self._index.operations_by_id.get(operation_id)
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
        projected = self._index.current(self.session_id, repository, action, target)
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
            for action, (report, freshness) in self._index.current_actions(
                self.session_id,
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
        timeline = self._index.timelines_by_repository.get(repository_id(repository), ())
        return [
            entry.report.model_copy(deep=True)
            for entry in timeline
            if action is None or entry.report.action is action
        ]

    def run_detail(self, fleet_run_id: str) -> FleetRunDetail | None:
        detail = self._index.run_detail(fleet_run_id)
        return detail.model_copy(deep=True) if detail is not None else None

    def active_run(self) -> FleetRunState | None:
        active = [state for state in self._index.run_states_by_id.values() if not state.status.terminal]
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
            for state in self._index.run_states_by_id.values()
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
            for revision, run_id in reversed(self._index.admitted_revisions)
            if before_revision is None or revision < before_revision
        ]
        page = candidates[: limit + 1]
        has_more = len(page) > limit
        items = [
            FleetRunHistoryItem(admitted_revision=revision, run=self._required_run_state(run_id))
            for revision, run_id in page[:limit]
        ]
        return FleetRunHistoryPage(
            journal_revision=self.revision,
            items=items,
            next_before_revision=items[-1].admitted_revision if has_more and items else None,
        )

    def run_events(self, fleet_run_id: str, after: int = 0) -> FleetRunEventBatch:
        run_events = self._index.events_by_run.get(fleet_run_id)
        state = self._index.run_states_by_id.get(fleet_run_id)
        if run_events is None or state is None:
            raise RunNotFound(f"Unknown fleet run: {fleet_run_id}")
        return FleetRunEventBatch(
            run=state.model_copy(deep=True),
            events=[event.model_copy(deep=True) for event in run_events if event.sequence > after],
            next_sequence=run_events[-1].sequence,
        )

    def _required_run_state(self, fleet_run_id: str) -> FleetRunState:
        state = self._index.run_states_by_id.get(fleet_run_id)
        if state is None:
            raise RunNotFound(f"Unknown fleet run: {fleet_run_id}")
        return state.model_copy(deep=True)
