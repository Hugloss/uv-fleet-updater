from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping

from uv_fleet.core.models.fleet import FleetRepository, OperationState
from uv_fleet.core.models.operation import OperationReport
from uv_fleet.core.models.provenance import SnapshotOperationSource
from uv_fleet.core.models.run import FleetRunDetail
from uv_fleet.core.vocabulary import FleetScope, OperationAction


@dataclass(frozen=True, slots=True)
class FleetProjectionContext:
    """One indexed input cut reused by every FleetSnapshot sub-projection."""

    repositories: tuple[FleetRepository, ...]
    included: tuple[FleetRepository, ...]
    active_fleet_run: FleetRunDetail | None
    latest_fleet_runs: tuple[FleetRunDetail, ...]
    latest_runs_by_action: Mapping[OperationAction, FleetRunDetail]
    current_updates_by_repository: Mapping[str, OperationState]
    source_operations: tuple[SnapshotOperationSource, ...]

    @classmethod
    def build(
        cls,
        repositories: list[FleetRepository] | tuple[FleetRepository, ...],
        active_fleet_run: FleetRunDetail | None,
        latest_fleet_runs: list[FleetRunDetail] | tuple[FleetRunDetail, ...],
    ) -> "FleetProjectionContext":
        repository_cut = tuple(repositories)
        included = tuple(repo for repo in repository_cut if repo.scope is FleetScope.INCLUDED)
        latest_cut = tuple(latest_fleet_runs)
        latest_by_action = MappingProxyType({detail.run.action: detail for detail in latest_cut})
        updates = MappingProxyType(
            {
                repository.repository.repository_id: repository.update
                for repository in included
                if repository.update is not None
            }
        )
        return cls(
            repositories=repository_cut,
            included=included,
            active_fleet_run=active_fleet_run,
            latest_fleet_runs=latest_cut,
            latest_runs_by_action=latest_by_action,
            current_updates_by_repository=updates,
            source_operations=_operation_sources(repository_cut, active_fleet_run, latest_cut),
        )

    def latest_run(self, action: OperationAction) -> FleetRunDetail | None:
        return self.latest_runs_by_action.get(action)

    def run_details(self) -> tuple[FleetRunDetail, ...]:
        if self.active_fleet_run is None or any(
            detail.run.fleet_run_id == self.active_fleet_run.run.fleet_run_id
            for detail in self.latest_fleet_runs
        ):
            return self.latest_fleet_runs
        return (*self.latest_fleet_runs, self.active_fleet_run)


def _operation_sources(
    repositories: tuple[FleetRepository, ...],
    active_fleet_run: FleetRunDetail | None,
    latest_fleet_runs: tuple[FleetRunDetail, ...],
) -> tuple[SnapshotOperationSource, ...]:
    reports: dict[str, OperationReport] = {}
    for repository in repositories:
        for _, state in repository.operation_states():
            if state is not None:
                reports[state.report.provenance.operation_id] = state.report
    details = list(latest_fleet_runs)
    if active_fleet_run is not None:
        details.append(active_fleet_run)
    for detail in details:
        for report in detail.operations:
            reports[report.provenance.operation_id] = report
    return tuple(
        sorted(
            (
                SnapshotOperationSource(
                    repository_id=report.repository.repository_id,
                    action=report.action,
                    operation_id=report.provenance.operation_id,
                    fleet_run_id=report.provenance.fleet_run_id,
                    policy_id=report.provenance.policy_id,
                )
                for report in reports.values()
            ),
            key=lambda item: (item.repository_id, item.action.value, item.operation_id),
        )
    )
