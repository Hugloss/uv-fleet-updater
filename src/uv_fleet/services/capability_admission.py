from __future__ import annotations

from dataclasses import dataclass

from uv_fleet.core.capability_model import CapabilityDefinition, CapabilityPrerequisite
from uv_fleet.core.errors import CapabilityUnavailable, TargetSelectionError
from uv_fleet.core.models.repository import RepositoryCatalogEntry
from uv_fleet.core.models.target import OperationTarget
from uv_fleet.core.projections import readiness_from_init
from uv_fleet.core.vocabulary import OperationAction, ResultFreshness
from uv_fleet.runtime.state import LocalStateReadView
from uv_fleet.services.target_selection import FleetTargetSelector


@dataclass(slots=True)
class FleetCapabilityAdmission:
    selectors: FleetTargetSelector

    def targets(
        self,
        capability: CapabilityDefinition,
        state: LocalStateReadView,
        target: OperationTarget | None,
        repository_ids: set[str] | None,
    ) -> list[RepositoryCatalogEntry]:
        if not capability.fleet_supported:
            raise CapabilityUnavailable(f"Fleet capability is not supported: {capability.capability_id}")
        selected = self.selectors.select(capability, state, target, repository_ids)
        for prerequisite in capability.prerequisites:
            self._validate(prerequisite, selected, capability.action, target, state)
        return selected

    def _validate(
        self,
        prerequisite: CapabilityPrerequisite,
        selected: list[RepositoryCatalogEntry],
        action: OperationAction,
        target: OperationTarget | None,
        state: LocalStateReadView,
    ) -> None:
        if prerequisite is CapabilityPrerequisite.READY_INIT:
            self._require_ready(selected, action, state)
            return
        if prerequisite is CapabilityPrerequisite.CURRENT_PLAN:
            if target is None:
                raise CapabilityUnavailable("Current-plan prerequisite requires typed campaign target")
            self._require_current_plan(selected, target, state)
            return
        raise CapabilityUnavailable(f"Unhandled capability prerequisite: {prerequisite}")

    @staticmethod
    def _require_ready(
        selected: list[RepositoryCatalogEntry],
        action: OperationAction,
        state: LocalStateReadView,
    ) -> None:
        not_ready: list[str] = []
        for entry in selected:
            current = state.journal.current(entry.repository.path, OperationAction.INIT)
            readiness = readiness_from_init(
                current.report if current else None,
                current.freshness if current else None,
            )
            if not readiness.can_update:
                not_ready.append(entry.repository.name)
        if not_ready:
            raise TargetSelectionError(
                "Run Initialize until every included repository is READY before "
                f"{action.value}: {', '.join(not_ready)}"
            )

    @staticmethod
    def _require_current_plan(
        selected: list[RepositoryCatalogEntry],
        target: OperationTarget,
        state: LocalStateReadView,
    ) -> None:
        blocked: list[str] = []
        for entry in selected:
            plan = state.journal.current(entry.repository.path, OperationAction.PLAN, target)
            if (
                plan is None
                or plan.freshness is not ResultFreshness.CURRENT
                or not plan.report.repository_verdict.successful
            ):
                blocked.append(entry.repository.name)
        if blocked:
            raise TargetSelectionError(
                f"Run a current successful Plan for {target.model_dump(mode='json')} before Update: "
                + ", ".join(sorted(blocked))
            )
