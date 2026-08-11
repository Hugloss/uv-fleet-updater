from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from uv_fleet.core.models.capability import CapabilityInfo, CapabilityTargetKind
from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.target import OperationTarget
from uv_fleet.core.vocabulary import CommandSafety, OperationAction, UvRecipeId, Verdict


class CapabilityRunnerKind(StrEnum):
    ENGINE = "ENGINE"
    RECIPE = "RECIPE"
    MIGRATION = "MIGRATION"
    CAMPAIGN = "CAMPAIGN"


class CapabilityTargetSelector(StrEnum):
    INCLUDED = "INCLUDED"
    DEPENDENCY_USAGE = "DEPENDENCY_USAGE"
    MIGRATION_SAFE = "MIGRATION_SAFE"
    REVIEW_READY = "REVIEW_READY"
    DEPENDENCY_GROUP_USAGE = "DEPENDENCY_GROUP_USAGE"
    PYTHON_PROJECT = "PYTHON_PROJECT"


class CapabilityPrerequisite(StrEnum):
    READY_INIT = "READY_INIT"
    CURRENT_PLAN = "CURRENT_PLAN"


@dataclass(frozen=True, slots=True)
class RecipeExecutionPolicy:
    argv: tuple[str, ...]
    structured_json: bool = False
    temporary_output: bool = False
    append_task_argv: bool = False
    audit_findings: bool = False
    failure_reason: ReasonCode = ReasonCode.OPERATION_FAILED
    failure_verdict: Verdict = Verdict.FAILED


@dataclass(frozen=True, slots=True)
class CapabilityDefinition:
    """One capability's public metadata, admission, execution and invalidation policy."""

    capability_id: str
    action: OperationAction
    label: str
    description: str
    runner_kind: CapabilityRunnerKind
    safety: CommandSafety
    target_kind: CapabilityTargetKind = CapabilityTargetKind.NONE
    selector: CapabilityTargetSelector = CapabilityTargetSelector.INCLUDED
    prerequisites: tuple[CapabilityPrerequisite, ...] = ()
    invalidates: frozenset[OperationAction] = frozenset()
    fleet_supported: bool = True
    parallel_safe: bool = False
    requires_uv_project: bool = True
    requires_ready_init: bool = False
    recipe: UvRecipeId | None = None
    user_configurable: bool = False
    produces_security_findings: bool = False
    produces_sbom: bool = False
    recipe_execution: RecipeExecutionPolicy | None = None

    def public_info(self) -> CapabilityInfo:
        return CapabilityInfo(
            capability_id=self.capability_id,
            action=self.action,
            label=self.label,
            description=self.description,
            target_kind=self.target_kind,
            fleet_supported=self.fleet_supported,
            parallel_safe=self.parallel_safe,
            requires_uv_project=self.requires_uv_project,
            requires_ready_init=self.requires_ready_init,
            safety=self.safety,
            recipe=self.recipe,
            user_configurable=self.user_configurable,
            produces_security_findings=self.produces_security_findings,
            produces_sbom=self.produces_sbom,
        )


@dataclass(frozen=True, slots=True)
class ResolvedCapabilityIntent:
    """One normalized action/target binding resolved exactly once at the service boundary."""

    definition: CapabilityDefinition
    action: OperationAction
    target: OperationTarget | None

    @property
    def capability_id(self) -> str:
        return self.definition.capability_id
