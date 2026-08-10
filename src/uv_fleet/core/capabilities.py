from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from uv_fleet.core.models.capability import CapabilityDescriptor, CapabilityTargetKind
from uv_fleet.core.models.enums import CommandSafety, OperationAction, UvRecipeId, Verdict
from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.target import (
    DependencyGroupTarget,
    DependencyTarget,
    MigrationTarget,
    OperationTarget,
    PythonTarget,
    UvRecipeTarget,
)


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
class CapabilityPolicy:
    descriptor: CapabilityDescriptor
    runner_kind: CapabilityRunnerKind
    selector: CapabilityTargetSelector = CapabilityTargetSelector.INCLUDED
    prerequisites: tuple[CapabilityPrerequisite, ...] = ()
    invalidates: frozenset[OperationAction] = frozenset()
    recipe_execution: RecipeExecutionPolicy | None = None

    @property
    def capability_id(self) -> str:
        return self.descriptor.capability_id


def _descriptor(
    capability_id: str,
    action: OperationAction,
    label: str,
    description: str,
    *,
    target_kind: CapabilityTargetKind = CapabilityTargetKind.NONE,
    fleet_supported: bool = True,
    parallel_safe: bool = False,
    requires_uv_project: bool = True,
    requires_ready_init: bool = False,
    safety: CommandSafety | None = None,
    recipe: UvRecipeId | None = None,
    user_configurable: bool = False,
    produces_security_findings: bool = False,
    produces_sbom: bool = False,
) -> CapabilityDescriptor:
    return CapabilityDescriptor(
        capability_id=capability_id,
        action=action,
        label=label,
        description=description,
        target_kind=target_kind,
        fleet_supported=fleet_supported,
        parallel_safe=parallel_safe,
        requires_uv_project=requires_uv_project,
        requires_ready_init=requires_ready_init,
        safety=safety,
        recipe=recipe,
        user_configurable=user_configurable,
        produces_security_findings=produces_security_findings,
        produces_sbom=produces_sbom,
    )


_INIT_INVALIDATES = frozenset({OperationAction.PLAN, OperationAction.UPDATE, OperationAction.VERIFY})
_UPDATE_INVALIDATES = frozenset({OperationAction.INIT, OperationAction.PLAN, OperationAction.VERIFY})
_REVIEW_INVALIDATES = frozenset({OperationAction.INIT, OperationAction.PLAN, OperationAction.VERIFY})
_ADOPT_INVALIDATES = frozenset(
    {
        OperationAction.INIT,
        OperationAction.PLAN,
        OperationAction.UPDATE,
        OperationAction.VERIFY,
        OperationAction.PREPARE_REVIEW,
    }
)


def _engine_policy(
    capability_id: str,
    action: OperationAction,
    label: str,
    description: str,
    *,
    target_kind: CapabilityTargetKind = CapabilityTargetKind.NONE,
    fleet_supported: bool = True,
    parallel_safe: bool = False,
    requires_ready_init: bool = False,
    selector: CapabilityTargetSelector = CapabilityTargetSelector.INCLUDED,
    prerequisites: tuple[CapabilityPrerequisite, ...] = (),
    invalidates: frozenset[OperationAction] = frozenset(),
) -> CapabilityPolicy:
    return CapabilityPolicy(
        descriptor=_descriptor(
            capability_id,
            action,
            label,
            description,
            target_kind=target_kind,
            fleet_supported=fleet_supported,
            parallel_safe=parallel_safe,
            requires_ready_init=requires_ready_init,
        ),
        runner_kind=CapabilityRunnerKind.ENGINE,
        selector=selector,
        prerequisites=prerequisites,
        invalidates=invalidates,
    )


def _recipe_policy(
    recipe: UvRecipeId,
    label: str,
    description: str,
    safety: CommandSafety,
    argv: tuple[str, ...],
    *,
    parallel_safe: bool = True,
    structured_json: bool = False,
    temporary_output: bool = False,
    append_task_argv: bool = False,
    audit_findings: bool = False,
    failure_reason: ReasonCode = ReasonCode.OPERATION_FAILED,
    failure_verdict: Verdict = Verdict.FAILED,
    user_configurable: bool = False,
    produces_sbom: bool = False,
) -> CapabilityPolicy:
    return CapabilityPolicy(
        descriptor=_descriptor(
            f"recipe:{recipe.value.lower().replace('_', '-')}",
            OperationAction.RECIPE,
            label,
            description,
            target_kind=CapabilityTargetKind.RECIPE,
            parallel_safe=parallel_safe,
            safety=safety,
            recipe=recipe,
            user_configurable=user_configurable,
            produces_security_findings=audit_findings,
            produces_sbom=produces_sbom,
        ),
        runner_kind=CapabilityRunnerKind.RECIPE,
        recipe_execution=RecipeExecutionPolicy(
            argv=argv,
            structured_json=structured_json,
            temporary_output=temporary_output,
            append_task_argv=append_task_argv,
            audit_findings=audit_findings,
            failure_reason=failure_reason,
            failure_verdict=failure_verdict,
        ),
    )


_POLICIES: tuple[CapabilityPolicy, ...] = (
    _engine_policy("status", OperationAction.STATUS, "Status", "Inspect repository state.", fleet_supported=False, parallel_safe=True),
    _engine_policy("initialize", OperationAction.INIT, "Initialize", "Establish current repository readiness.", parallel_safe=True, invalidates=_INIT_INVALIDATES),
    _engine_policy("plan", OperationAction.PLAN, "Plan updates", "Plan dependency updates without changing the repository.", parallel_safe=True, requires_ready_init=True, prerequisites=(CapabilityPrerequisite.READY_INIT,)),
    _engine_policy("dependency-plan", OperationAction.PLAN, "Plan dependency", "Plan one dependency update across repositories that use it.", target_kind=CapabilityTargetKind.DEPENDENCY, parallel_safe=True, requires_ready_init=True, selector=CapabilityTargetSelector.DEPENDENCY_USAGE, prerequisites=(CapabilityPrerequisite.READY_INIT,)),
    _engine_policy("update", OperationAction.UPDATE, "Update", "Apply dependency updates and validate the result.", requires_ready_init=True, prerequisites=(CapabilityPrerequisite.READY_INIT,), invalidates=_UPDATE_INVALIDATES),
    _engine_policy("dependency-update", OperationAction.UPDATE, "Update dependency", "Apply one previously planned dependency update.", target_kind=CapabilityTargetKind.DEPENDENCY, requires_ready_init=True, selector=CapabilityTargetSelector.DEPENDENCY_USAGE, prerequisites=(CapabilityPrerequisite.READY_INIT, CapabilityPrerequisite.CURRENT_PLAN), invalidates=_UPDATE_INVALIDATES),
    _engine_policy("verify", OperationAction.VERIFY, "Verify", "Verify the current repository state.", parallel_safe=False),
    _engine_policy("git-ready", OperationAction.GIT_READY, "Git ready", "Inspect Git readiness.", fleet_supported=False, parallel_safe=True),
    _engine_policy("git-prepare", OperationAction.GIT_PREPARE, "Git prepare", "Prepare Git state for execution.", fleet_supported=False, invalidates=frozenset(action for action in OperationAction if action is not OperationAction.GIT_PREPARE)),
    _engine_policy("prepare-review", OperationAction.PREPARE_REVIEW, "Prepare review", "Create a local review branch and commit for verified dependency changes.", selector=CapabilityTargetSelector.REVIEW_READY, invalidates=_REVIEW_INVALIDATES),
    _engine_policy("dependency-prepare-review", OperationAction.PREPARE_REVIEW, "Prepare dependency review", "Create a local review branch and commit for one targeted dependency update.", target_kind=CapabilityTargetKind.DEPENDENCY, selector=CapabilityTargetSelector.REVIEW_READY, invalidates=_REVIEW_INVALIDATES),
    CapabilityPolicy(
        descriptor=_descriptor(
            "python-plan", OperationAction.PLAN, "Plan Python runtime",
            "Check one Python runtime upgrade across eligible repositories.",
            target_kind=CapabilityTargetKind.PYTHON, parallel_safe=True, requires_ready_init=True,
        ),
        runner_kind=CapabilityRunnerKind.CAMPAIGN,
        selector=CapabilityTargetSelector.PYTHON_PROJECT,
        prerequisites=(CapabilityPrerequisite.READY_INIT,),
    ),
    CapabilityPolicy(
        descriptor=_descriptor(
            "python-update", OperationAction.UPDATE, "Update Python runtime",
            "Apply one previously planned Python runtime upgrade.",
            target_kind=CapabilityTargetKind.PYTHON, requires_ready_init=True,
        ),
        runner_kind=CapabilityRunnerKind.CAMPAIGN,
        selector=CapabilityTargetSelector.PYTHON_PROJECT,
        prerequisites=(CapabilityPrerequisite.READY_INIT, CapabilityPrerequisite.CURRENT_PLAN),
        invalidates=_UPDATE_INVALIDATES,
    ),
    CapabilityPolicy(
        descriptor=_descriptor(
            "python-prepare-review", OperationAction.PREPARE_REVIEW, "Prepare Python review",
            "Create a local review branch and commit for a verified Python runtime upgrade.",
            target_kind=CapabilityTargetKind.PYTHON,
        ),
        runner_kind=CapabilityRunnerKind.CAMPAIGN,
        selector=CapabilityTargetSelector.REVIEW_READY,
        invalidates=_REVIEW_INVALIDATES,
    ),
    CapabilityPolicy(
        descriptor=_descriptor(
            "group-plan", OperationAction.PLAN, "Plan dependency group",
            "Plan upgrades for one UV dependency group across repositories that declare it.",
            target_kind=CapabilityTargetKind.DEPENDENCY_GROUP, parallel_safe=True, requires_ready_init=True,
        ),
        runner_kind=CapabilityRunnerKind.CAMPAIGN,
        selector=CapabilityTargetSelector.DEPENDENCY_GROUP_USAGE,
        prerequisites=(CapabilityPrerequisite.READY_INIT,),
    ),
    CapabilityPolicy(
        descriptor=_descriptor(
            "group-update", OperationAction.UPDATE, "Update dependency group",
            "Apply one previously planned UV dependency-group upgrade.",
            target_kind=CapabilityTargetKind.DEPENDENCY_GROUP, requires_ready_init=True,
        ),
        runner_kind=CapabilityRunnerKind.CAMPAIGN,
        selector=CapabilityTargetSelector.DEPENDENCY_GROUP_USAGE,
        prerequisites=(CapabilityPrerequisite.READY_INIT, CapabilityPrerequisite.CURRENT_PLAN),
        invalidates=_UPDATE_INVALIDATES,
    ),
    CapabilityPolicy(
        descriptor=_descriptor(
            "group-prepare-review", OperationAction.PREPARE_REVIEW, "Prepare group review",
            "Create a local review branch and commit for a verified dependency-group upgrade.",
            target_kind=CapabilityTargetKind.DEPENDENCY_GROUP,
        ),
        runner_kind=CapabilityRunnerKind.CAMPAIGN,
        selector=CapabilityTargetSelector.REVIEW_READY,
        invalidates=_REVIEW_INVALIDATES,
    ),
    _recipe_policy(UvRecipeId.LOCK_CHECK, "Lock check", "Verify uv.lock is present and up to date without changing it.", CommandSafety.READ_ONLY, ("uv", "lock", "--check"), failure_reason=ReasonCode.LOCK_DRIFT, failure_verdict=Verdict.MANUAL_ACTION_REQUIRED),
    _recipe_policy(UvRecipeId.OUTDATED, "Outdated dependencies", "Show the latest available version for dependencies in the project tree.", CommandSafety.READ_ONLY, ("uv", "tree", "--outdated", "--locked")),
    _recipe_policy(UvRecipeId.FORMAT_CHECK, "Format check", "Run the UV/Ruff formatter in check-only mode.", CommandSafety.READ_ONLY, ("uv", "--preview-features", "format-command", "format", "--check"), failure_reason=ReasonCode.VERIFICATION_FAILED),
    _recipe_policy(UvRecipeId.TYPE_CHECK, "Type check", "Run UV project checks (currently ty type checking).", CommandSafety.READ_ONLY, ("uv", "--preview-features", "check-command", "check", "--isolated", "--locked"), failure_reason=ReasonCode.VERIFICATION_FAILED),
    _recipe_policy(UvRecipeId.AUDIT, "Security audit", "Audit locked project dependencies for vulnerabilities and adverse package status.", CommandSafety.READ_ONLY, ("uv", "--preview-features", "audit-command,json-output", "audit", "--locked", "--output-format", "json"), structured_json=True, audit_findings=True),
    _recipe_policy(UvRecipeId.SYNC_LOCKED, "Locked sync", "Synchronize the local project environment without changing uv.lock.", CommandSafety.ENVIRONMENT_MUTATION, ("uv", "sync", "--locked")),
    _recipe_policy(UvRecipeId.BUILD, "Build package", "Build distributions into an isolated temporary output directory.", CommandSafety.READ_ONLY, ("uv", "build", "--out-dir", "{tempdir}"), temporary_output=True, failure_reason=ReasonCode.VERIFICATION_FAILED),
    _recipe_policy(UvRecipeId.SBOM, "CycloneDX SBOM", "Export the locked dependency graph as CycloneDX 1.5 JSON.", CommandSafety.READ_ONLY, ("uv", "--preview-features", "sbom-export", "export", "--format", "cyclonedx1.5", "--frozen"), structured_json=True, produces_sbom=True),
    _recipe_policy(UvRecipeId.RUN_TASK, "Project task", "Run one executable through uv run with argv-safe arguments.", CommandSafety.WORKTREE_MUTATION, ("uv", "run", "--locked"), append_task_argv=True, user_configurable=True),
    CapabilityPolicy(
        descriptor=_descriptor(
            "adopt-uv",
            OperationAction.ADOPT_UV,
            "Adopt UV",
            "Migrate a safely supported Python repository to UV and prepare it for review.",
            target_kind=CapabilityTargetKind.MIGRATION,
            parallel_safe=False,
            requires_uv_project=False,
        ),
        runner_kind=CapabilityRunnerKind.MIGRATION,
        selector=CapabilityTargetSelector.MIGRATION_SAFE,
        invalidates=_ADOPT_INVALIDATES,
    ),
)


class CapabilityRegistry:
    """Single semantic registry for supported operation intent and execution policy."""

    def __init__(self, policies: tuple[CapabilityPolicy, ...]) -> None:
        self._policies = policies
        ids = [policy.capability_id for policy in policies]
        if len(ids) != len(set(ids)):
            raise ValueError("Capability IDs must be unique")
        recipe_ids = [policy.descriptor.recipe for policy in policies if policy.descriptor.recipe is not None]
        if set(recipe_ids) != set(UvRecipeId) or len(recipe_ids) != len(set(recipe_ids)):
            raise ValueError("Every UV recipe must have exactly one capability policy")

    def policies(self) -> tuple[CapabilityPolicy, ...]:
        return self._policies

    def descriptors(self, *, fleet_only: bool = False) -> list[CapabilityDescriptor]:
        return [
            policy.descriptor.model_copy(deep=True)
            for policy in self._policies
            if not fleet_only or policy.descriptor.fleet_supported
        ]

    def recipe_policies(self, *, configurable: bool | None = None) -> list[CapabilityPolicy]:
        policies = [policy for policy in self._policies if policy.descriptor.recipe is not None]
        if configurable is None:
            return policies
        return [policy for policy in policies if policy.descriptor.user_configurable is configurable]

    def recipe(self, recipe: UvRecipeId) -> CapabilityPolicy:
        matches = [policy for policy in self.recipe_policies() if policy.descriptor.recipe is recipe]
        if len(matches) != 1:
            raise ValueError(f"Capability registry invariant violated for recipe {recipe.value}")
        return matches[0]

    def resolve(self, action: OperationAction, target: OperationTarget | None = None) -> CapabilityPolicy:
        kind = target_kind(target)
        candidates = [
            policy
            for policy in self._policies
            if policy.descriptor.action is action and policy.descriptor.target_kind is kind
        ]
        if isinstance(target, UvRecipeTarget):
            candidates = [policy for policy in candidates if policy.descriptor.recipe is target.recipe]
        if len(candidates) != 1:
            target_label = getattr(target, "kind", None) or "none"
            raise ValueError(f"Unsupported operation capability: action={action.value}, target={target_label}")
        return candidates[0]

    def fleet_actions(self) -> frozenset[OperationAction]:
        return frozenset(
            policy.descriptor.action for policy in self._policies if policy.descriptor.fleet_supported
        )

    def invalidates(self, later_action: OperationAction, earlier_action: OperationAction) -> bool:
        return any(
            earlier_action in policy.invalidates
            for policy in self._policies
            if policy.descriptor.action is later_action
        )


CAPABILITY_REGISTRY = CapabilityRegistry(_POLICIES)


def capability_policies() -> tuple[CapabilityPolicy, ...]:
    return CAPABILITY_REGISTRY.policies()


def capability_descriptors(*, fleet_only: bool = False) -> list[CapabilityDescriptor]:
    return CAPABILITY_REGISTRY.descriptors(fleet_only=fleet_only)


def recipe_capability_policies(*, configurable: bool | None = None) -> list[CapabilityPolicy]:
    return CAPABILITY_REGISTRY.recipe_policies(configurable=configurable)


def recipe_capability(recipe: UvRecipeId) -> CapabilityPolicy:
    return CAPABILITY_REGISTRY.recipe(recipe)


def target_kind(target: OperationTarget | None) -> CapabilityTargetKind:
    if target is None:
        return CapabilityTargetKind.NONE
    if isinstance(target, DependencyTarget):
        return CapabilityTargetKind.DEPENDENCY
    if isinstance(target, DependencyGroupTarget):
        return CapabilityTargetKind.DEPENDENCY_GROUP
    if isinstance(target, PythonTarget):
        return CapabilityTargetKind.PYTHON
    if isinstance(target, UvRecipeTarget):
        return CapabilityTargetKind.RECIPE
    if isinstance(target, MigrationTarget):
        return CapabilityTargetKind.MIGRATION
    raise TypeError(f"Unknown operation target: {type(target)!r}")


def capability_for(action: OperationAction, target: OperationTarget | None = None) -> CapabilityPolicy:
    return CAPABILITY_REGISTRY.resolve(action, target)


def validate_operation_intent(action: OperationAction, target: OperationTarget | None) -> None:
    capability_for(action, target)


def fleet_supported_actions() -> frozenset[OperationAction]:
    return CAPABILITY_REGISTRY.fleet_actions()


def action_invalidates(later_action: OperationAction, earlier_action: OperationAction) -> bool:
    return CAPABILITY_REGISTRY.invalidates(later_action, earlier_action)
