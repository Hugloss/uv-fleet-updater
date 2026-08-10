from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from uv_fleet.core.identity import repository_id
from uv_fleet.core.models.operation import OperationReport
from uv_fleet.core.models.run import FleetRunDetail, FleetRunEvent, FleetRunState
from uv_fleet.core.models.target import OperationTarget
from uv_fleet.core.result_lifecycle import result_freshness
from uv_fleet.core.run_projection import completed_operation_ids, project_fleet_run
from uv_fleet.core.vocabulary import FleetRunEventType, OperationAction, ResultFreshness
from uv_fleet.runtime.journal_facts import (
    FleetOperationCommitted,
    JournalEntry,
    OperationCommitted,
    RunEventCommitted,
)

OperationFact = OperationCommitted | FleetOperationCommitted


@dataclass(frozen=True, slots=True)
class JournalProjectionContext:
    """Indexed, request-local projection cut derived entirely from immutable journal facts."""

    session_id: str
    operation_facts: tuple[OperationFact, ...]
    operations_by_id: dict[str, OperationReport]
    timelines_by_repository: dict[str, tuple[OperationFact, ...]]
    events_by_run: dict[str, tuple[FleetRunEvent, ...]]
    run_states_by_id: dict[str, FleetRunState]
    queued_revisions: tuple[tuple[int, str], ...]

    @classmethod
    def build(
        cls,
        entries: tuple[JournalEntry, ...],
        session_id: str,
    ) -> "JournalProjectionContext":
        operation_facts = tuple(
            entry
            for entry in entries
            if isinstance(entry, (OperationCommitted, FleetOperationCommitted))
        )
        operations_by_id = {
            entry.report.provenance.operation_id: entry.report
            for entry in operation_facts
        }
        timelines: dict[str, list[OperationFact]] = {}
        events: dict[str, list[FleetRunEvent]] = {}
        queued: list[tuple[int, str]] = []
        for entry in operation_facts:
            timelines.setdefault(entry.report.repository.repository_id, []).append(entry)
        for entry in entries:
            if not isinstance(entry, (RunEventCommitted, FleetOperationCommitted)):
                continue
            events.setdefault(entry.event.fleet_run_id, []).append(entry.event)
            if entry.event.event_type is FleetRunEventType.RUN_QUEUED:
                queued.append((entry.revision, entry.event.fleet_run_id))
        events_by_run = {run_id: tuple(items) for run_id, items in events.items()}
        run_states = {
            run_id: project_fleet_run(list(run_events), operations_by_id.get)
            for run_id, run_events in events_by_run.items()
        }
        return cls(
            session_id=session_id,
            operation_facts=operation_facts,
            operations_by_id=operations_by_id,
            timelines_by_repository={key: tuple(value) for key, value in timelines.items()},
            events_by_run=events_by_run,
            run_states_by_id=run_states,
            queued_revisions=tuple(queued),
        )

    def operation(self, operation_id: str) -> OperationReport | None:
        return self.operations_by_id.get(operation_id)

    def current(
        self,
        repository: Path | str,
        action: OperationAction,
        target: OperationTarget | None,
    ) -> tuple[OperationReport, ResultFreshness] | None:
        if target is None:
            return self.current_actions(repository, (action,)).get(action)
        timeline = self.timelines_by_repository.get(repository_id(repository), ())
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
        return entry.report, freshness

    def current_actions(
        self,
        repository: Path | str,
        actions: tuple[OperationAction, ...],
    ) -> dict[OperationAction, tuple[OperationReport, ResultFreshness]]:
        """Resolve the latest untargeted state for several actions in one reverse timeline pass."""
        remaining = set(actions)
        if not remaining:
            return {}
        timeline = self.timelines_by_repository.get(repository_id(repository), ())
        later_actions: list[OperationAction] = []
        result: dict[OperationAction, tuple[OperationReport, ResultFreshness]] = {}
        for entry in reversed(timeline):
            action = entry.report.action
            if action in remaining:
                freshness = result_freshness(action, later_actions)
                if entry.session_id != self.session_id:
                    freshness = ResultFreshness.STALE
                result[action] = (entry.report, freshness)
                remaining.remove(action)
                if not remaining:
                    break
            later_actions.append(action)
        return result

    def history(self, repository: Path | str, action: OperationAction | None) -> tuple[OperationReport, ...]:
        timeline = self.timelines_by_repository.get(repository_id(repository), ())
        return tuple(
            entry.report
            for entry in timeline
            if action is None or entry.report.action is action
        )

    def events(self, fleet_run_id: str) -> tuple[FleetRunEvent, ...] | None:
        return self.events_by_run.get(fleet_run_id)

    def state(self, fleet_run_id: str) -> FleetRunState | None:
        return self.run_states_by_id.get(fleet_run_id)

    def detail(self, fleet_run_id: str) -> FleetRunDetail | None:
        state = self.state(fleet_run_id)
        run_events = self.events(fleet_run_id)
        if state is None or run_events is None:
            return None
        reports = [
            self.operations_by_id[operation_id]
            for operation_id in completed_operation_ids(list(run_events))
        ]
        return FleetRunDetail(run=state, operations=reports)
