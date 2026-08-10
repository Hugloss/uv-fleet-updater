from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from uv_fleet.core.capabilities import (
    CapabilityPolicy,
    CapabilityPrerequisite,
    CapabilityTargetSelector,
    capability_for,
)
from uv_fleet.core.vocabulary import FleetScope, OperationAction, PythonCampaignMode, ResultFreshness
from uv_fleet.core.models.fleet import FleetRepository, FleetSnapshot, OperationState
from uv_fleet.core.models.operation import OperationExecution
from uv_fleet.core.models.repository import RepositoryCatalogEntry, RepositoryIdentity
from uv_fleet.core.models.target import DependencyGroupTarget, DependencyTarget, OperationTarget, PythonTarget
from uv_fleet.core.projections import (
    build_fleet_repository,
    build_fleet_snapshot,
    build_operation_state,
    build_review_preparation,
    readiness_from_init,
)
from uv_fleet.runtime.coordinator import ExecutionSession
from uv_fleet.runtime.journal_view import JournalReadView
from uv_fleet.runtime.state import LocalState, LocalStateReadView
from uv_fleet.services.campaigns import dependency_group_packages, is_simple_requires_python, python_configuration
from uv_fleet.services.dependencies import dependency_usage
from uv_fleet.services.fleet_execution import execute_fleet_operations
from uv_fleet.services.migration import MigrationService
from uv_fleet.services.operations import OperationService
from uv_fleet.services.repositories import RepositoryService

StartCallback = Callable[[RepositoryIdentity], None]
CancelCallback = Callable[[], bool]


class FleetService:
    """Fleet projections and admission driven by the canonical capability registry."""

    def __init__(
        self,
        repositories: RepositoryService,
        operations: OperationService,
        state: LocalState,
        migration: MigrationService,
    ) -> None:
        self._repositories = repositories
        self._operations = operations
        self._state = state
        self._migration = migration

    def snapshot(self) -> FleetSnapshot:
        state = self._state.read_view()
        journal = state.journal
        repositories = [self._view(entry, journal) for entry in self._repositories.list(state)]
        return build_fleet_snapshot(
            repositories,
            state_revision=state.state_revision,
            journal_revision=journal.revision,
            active_fleet_run=journal.active_run_detail(),
            latest_fleet_runs=journal.latest_run_details(),
        )

    def targets(
        self,
        action: OperationAction,
        *,
        target: OperationTarget | None = None,
        repository_ids: set[str] | None = None,
    ) -> list[RepositoryCatalogEntry]:
        capability = capability_for(action, target)
        if not capability.descriptor.fleet_supported:
            raise ValueError(f"Fleet capability is not supported: {capability.capability_id}")
        state = self._state.read_view()
        selected = self._select_targets(capability, state, target, repository_ids)
        for prerequisite in capability.prerequisites:
            self._validate_prerequisite(prerequisite, selected, action, target, state.journal)
        return selected

    def execute(
        self,
        action: OperationAction,
        *,
        fleet_run_id: str,
        targets: list[RepositoryCatalogEntry],
        target: OperationTarget | None,
        on_start: StartCallback,
        fleet_execution: ExecutionSession,
        cancel_requested: CancelCallback,
    ) -> list[OperationExecution]:
        capability = capability_for(action, target)
        return execute_fleet_operations(
            self._operations,
            targets,
            action,
            fleet_run_id,
            target,
            on_start,
            fleet_execution,
            cancel_requested,
            parallel_safe=capability.descriptor.parallel_safe,
        )

    def _select_targets(
        self,
        capability: CapabilityPolicy,
        state: LocalStateReadView,
        target: OperationTarget | None,
        repository_ids: set[str] | None,
    ) -> list[RepositoryCatalogEntry]:
        selector = capability.selector
        if selector is CapabilityTargetSelector.MIGRATION_SAFE:
            return self._migration.safe_targets(state, repository_ids)

        catalog = self._repositories.list(state)
        if selector is CapabilityTargetSelector.REVIEW_READY:
            selected = self._review_targets(catalog, state.journal, target)
        else:
            selected = [entry for entry in catalog if entry.scope is FleetScope.INCLUDED]
            if selector is CapabilityTargetSelector.DEPENDENCY_USAGE:
                assert isinstance(target, DependencyTarget)
                selected = [entry for entry in selected if dependency_usage(entry.repository.path, target) is not None]
                if not selected:
                    raise ValueError(f"No included repositories use dependency {target.package}")
            elif selector is CapabilityTargetSelector.DEPENDENCY_GROUP_USAGE:
                assert isinstance(target, DependencyGroupTarget)
                selected = [
                    entry for entry in selected
                    if dependency_group_packages(entry.repository.path, target.group) is not None
                ]
                if not selected:
                    raise ValueError(f"No included repositories declare dependency group {target.group}")
            elif selector is CapabilityTargetSelector.PYTHON_PROJECT:
                assert isinstance(target, PythonTarget)
                if target.mode is PythonCampaignMode.MINIMUM_SUPPORTED:
                    selected = [
                        entry
                        for entry in selected
                        if is_simple_requires_python(python_configuration(entry.repository.path)[0])
                    ]
                    if not selected:
                        raise ValueError("No repositories have an automatically updatable requires-python lower bound")

        if repository_ids is not None:
            eligible_by_id = {entry.repository.repository_id: entry for entry in selected}
            missing = repository_ids - set(eligible_by_id)
            if missing:
                raise ValueError(
                    "Requested repositories are not eligible fleet targets: " + ", ".join(sorted(missing))
                )
            selected = [entry for entry in selected if entry.repository.repository_id in repository_ids]
        if not selected:
            raise ValueError(f"No repositories are eligible for capability {capability.capability_id}")
        return selected

    def _review_targets(
        self,
        catalog: list[RepositoryCatalogEntry],
        journal: JournalReadView,
        target: OperationTarget | None,
    ) -> list[RepositoryCatalogEntry]:
        review = build_review_preparation(
            [self._view(entry, journal) for entry in catalog],
            journal.latest_run_details(),
        )
        if review is None or review.target != target:
            raise ValueError("No repositories have verified dependency changes ready for review")
        reviewable_ids = {repository.repository_id for repository in review.repositories}
        selected = [
            entry
            for entry in catalog
            if entry.scope is FleetScope.INCLUDED and entry.repository.repository_id in reviewable_ids
        ]
        if not selected:
            raise ValueError("No repositories have verified dependency changes ready for review")
        return selected

    def _validate_prerequisite(
        self,
        prerequisite: CapabilityPrerequisite,
        selected: list[RepositoryCatalogEntry],
        action: OperationAction,
        target: OperationTarget | None,
        journal: JournalReadView,
    ) -> None:
        if prerequisite is CapabilityPrerequisite.READY_INIT:
            self._require_ready(selected, action, journal)
            return
        if prerequisite is CapabilityPrerequisite.CURRENT_PLAN:
            if target is None:
                raise RuntimeError("Current-plan prerequisite requires typed campaign target")
            self._require_current_plan(selected, target, journal)
            return
        raise RuntimeError(f"Unhandled capability prerequisite: {prerequisite}")

    def _view(self, entry: RepositoryCatalogEntry, journal: JournalReadView) -> FleetRepository:
        if entry.scope is FleetScope.EXCLUDED:
            return build_fleet_repository(entry)
        path = entry.repository.path
        return build_fleet_repository(
            entry,
            init=self._operation_state(journal, path, OperationAction.INIT),
            plan=self._operation_state(journal, path, OperationAction.PLAN),
            update=self._operation_state(journal, path, OperationAction.UPDATE),
            verify=self._operation_state(journal, path, OperationAction.VERIFY),
        )

    @staticmethod
    def _operation_state(journal: JournalReadView, path: Path, action: OperationAction) -> OperationState | None:
        current = journal.current(path, action)
        if current is None:
            return None
        return build_operation_state(current.report, current.freshness)

    @staticmethod
    def _require_ready(
        included: list[RepositoryCatalogEntry],
        action: OperationAction,
        journal: JournalReadView,
    ) -> None:
        not_ready: list[str] = []
        for entry in included:
            current = journal.current(entry.repository.path, OperationAction.INIT)
            readiness = readiness_from_init(
                current.report if current else None,
                current.freshness if current else None,
            )
            if not readiness.can_update:
                not_ready.append(entry.repository.name)
        if not_ready:
            raise ValueError(
                "Run Initialize until every included repository is READY before "
                f"{action.value}: {', '.join(not_ready)}"
            )

    @staticmethod
    def _require_current_plan(
        included: list[RepositoryCatalogEntry],
        target: OperationTarget,
        journal: JournalReadView,
    ) -> None:
        blocked: list[str] = []
        for entry in included:
            plan = journal.current(entry.repository.path, OperationAction.PLAN, target)
            if (
                plan is None
                or plan.freshness is not ResultFreshness.CURRENT
                or not plan.report.repository_verdict.successful
            ):
                blocked.append(entry.repository.name)
        if blocked:
            raise ValueError(
                f"Run a current successful Plan for {target.model_dump(mode='json')} before Update: "
                + ", ".join(sorted(blocked))
            )
