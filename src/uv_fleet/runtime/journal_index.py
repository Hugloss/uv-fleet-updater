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
    OperationFact,
    RunEventCommitted,
)


@dataclass(frozen=True, slots=True)
class JournalIndex:
    """Private disposable index for one already-verified Journal read cut."""

    operation_facts: tuple[OperationFact, ...]
    operations_by_id: dict[str, OperationReport]
    timelines_by_repository: dict[str, tuple[OperationFact, ...]]
    events_by_run: dict[str, tuple[FleetRunEvent, ...]]
    run_states_by_id: dict[str, FleetRunState]
    admitted_revisions: tuple[tuple[int, str], ...]

    @classmethod
    def build(cls, entries: tuple[JournalEntry, ...]) -> "JournalIndex":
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
        run_events: dict[str, list[FleetRunEvent]] = {}
        queued: list[tuple[int, str]] = []
        for entry in operation_facts:
            timelines.setdefault(entry.report.repository.repository_id, []).append(entry)
        for entry in entries:
            if not isinstance(entry, (RunEventCommitted, FleetOperationCommitted)):
                continue
            run_events.setdefault(entry.event.fleet_run_id, []).append(entry.event)
            if entry.event.event_type is FleetRunEventType.RUN_ADMITTED:
                queued.append((entry.revision, entry.event.fleet_run_id))
        events_by_run = {run_id: tuple(items) for run_id, items in run_events.items()}
        return cls(
            operation_facts=operation_facts,
            operations_by_id=operations_by_id,
            timelines_by_repository={key: tuple(value) for key, value in timelines.items()},
            events_by_run=events_by_run,
            run_states_by_id={
                run_id: project_fleet_run(list(events_for_run), operations_by_id.get)
                for run_id, events_for_run in events_by_run.items()
            },
            admitted_revisions=tuple(queued),
        )

    def current(
        self,
        session_id: str,
        repository: Path | str,
        action: OperationAction,
        target: OperationTarget | None,
    ) -> tuple[OperationReport, ResultFreshness] | None:
        if target is None:
            return self.current_actions(session_id, repository, (action,)).get(action)
        timeline = self.timelines_by_repository.get(repository_id(repository), ())
        index = next(
            (
                index
                for index in range(len(timeline) - 1, -1, -1)
                if timeline[index].report.action is action and timeline[index].report.target == target
            ),
            None,
        )
        if index is None:
            return None
        entry = timeline[index]
        freshness = result_freshness(action, [item.report.action for item in timeline[index + 1 :]])
        if entry.session_id != session_id:
            freshness = ResultFreshness.STALE
        return entry.report, freshness

    def current_actions(
        self,
        session_id: str,
        repository: Path | str,
        actions: tuple[OperationAction, ...],
    ) -> dict[OperationAction, tuple[OperationReport, ResultFreshness]]:
        remaining = set(actions)
        timeline = self.timelines_by_repository.get(repository_id(repository), ())
        later_actions: list[OperationAction] = []
        result: dict[OperationAction, tuple[OperationReport, ResultFreshness]] = {}
        for entry in reversed(timeline):
            action = entry.report.action
            if action in remaining:
                freshness = result_freshness(action, later_actions)
                if entry.session_id != session_id:
                    freshness = ResultFreshness.STALE
                result[action] = (entry.report, freshness)
                remaining.remove(action)
                if not remaining:
                    break
            later_actions.append(action)
        return result

    def run_detail(self, fleet_run_id: str) -> FleetRunDetail | None:
        state = self.run_states_by_id.get(fleet_run_id)
        run_events = self.events_by_run.get(fleet_run_id)
        if state is None or run_events is None:
            return None
        reports = [
            self.operations_by_id[operation_id]
            for operation_id in completed_operation_ids(list(run_events))
        ]
        return FleetRunDetail(run=state, operations=reports)
