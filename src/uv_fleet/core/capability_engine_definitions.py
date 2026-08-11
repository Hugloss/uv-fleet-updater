from __future__ import annotations

from uv_fleet.core.capability_model import (
    CapabilityDefinition,
    CapabilityPrerequisite,
    CapabilityRunnerKind,
    CapabilityTargetSelector,
)
from uv_fleet.core.models.capability import CapabilityTargetKind
from uv_fleet.core.vocabulary import CommandSafety, OperationAction

_INIT_INVALIDATES = frozenset({OperationAction.PLAN, OperationAction.UPDATE, OperationAction.VERIFY})
_UPDATE_INVALIDATES = frozenset({OperationAction.INIT, OperationAction.PLAN, OperationAction.VERIFY})
_REVIEW_INVALIDATES = frozenset({OperationAction.INIT, OperationAction.PLAN, OperationAction.VERIFY})


def _engine(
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
    safety: CommandSafety,
) -> CapabilityDefinition:
    return CapabilityDefinition(
        capability_id=capability_id,
        action=action,
        label=label,
        description=description,
        runner_kind=CapabilityRunnerKind.ENGINE,
        target_kind=target_kind,
        fleet_supported=fleet_supported,
        parallel_safe=parallel_safe,
        requires_ready_init=requires_ready_init,
        selector=selector,
        prerequisites=prerequisites,
        invalidates=invalidates,
        safety=safety,
    )


ENGINE_CAPABILITIES: tuple[CapabilityDefinition, ...] = (
    _engine("status", OperationAction.STATUS, "Status", "Inspect repository state.", fleet_supported=False, parallel_safe=True, safety=CommandSafety.READ_ONLY),
    _engine("initialize", OperationAction.INIT, "Initialize", "Establish current repository readiness.", parallel_safe=True, invalidates=_INIT_INVALIDATES, safety=CommandSafety.READ_ONLY),
    _engine("plan", OperationAction.PLAN, "Plan updates", "Plan dependency updates without changing the repository.", parallel_safe=True, requires_ready_init=True, prerequisites=(CapabilityPrerequisite.READY_INIT,), safety=CommandSafety.READ_ONLY),
    _engine("dependency-plan", OperationAction.PLAN, "Plan dependency", "Plan one dependency update across repositories that use it.", target_kind=CapabilityTargetKind.DEPENDENCY, parallel_safe=True, requires_ready_init=True, selector=CapabilityTargetSelector.DEPENDENCY_USAGE, prerequisites=(CapabilityPrerequisite.READY_INIT,), safety=CommandSafety.READ_ONLY),
    _engine("update", OperationAction.UPDATE, "Update", "Apply dependency updates and validate the result.", requires_ready_init=True, prerequisites=(CapabilityPrerequisite.READY_INIT,), invalidates=_UPDATE_INVALIDATES, safety=CommandSafety.WORKTREE_MUTATION),
    _engine("dependency-update", OperationAction.UPDATE, "Update dependency", "Apply one previously planned dependency update.", target_kind=CapabilityTargetKind.DEPENDENCY, requires_ready_init=True, selector=CapabilityTargetSelector.DEPENDENCY_USAGE, prerequisites=(CapabilityPrerequisite.READY_INIT, CapabilityPrerequisite.CURRENT_PLAN), invalidates=_UPDATE_INVALIDATES, safety=CommandSafety.WORKTREE_MUTATION),
    _engine("verify", OperationAction.VERIFY, "Verify", "Verify the current repository state.", safety=CommandSafety.ENVIRONMENT_MUTATION),
    _engine("git-ready", OperationAction.GIT_READY, "Git ready", "Inspect Git readiness.", fleet_supported=False, parallel_safe=True, safety=CommandSafety.READ_ONLY),
    _engine("git-prepare", OperationAction.GIT_PREPARE, "Git prepare", "Prepare Git state for execution.", fleet_supported=False, invalidates=frozenset(action for action in OperationAction if action is not OperationAction.GIT_PREPARE), safety=CommandSafety.WORKTREE_MUTATION),
    _engine("prepare-review", OperationAction.PREPARE_REVIEW, "Prepare review", "Create a local review branch and commit for verified dependency changes.", selector=CapabilityTargetSelector.REVIEW_READY, invalidates=_REVIEW_INVALIDATES, safety=CommandSafety.WORKTREE_MUTATION),
    _engine("dependency-prepare-review", OperationAction.PREPARE_REVIEW, "Prepare dependency review", "Create a local review branch and commit for one targeted dependency update.", target_kind=CapabilityTargetKind.DEPENDENCY, selector=CapabilityTargetSelector.REVIEW_READY, invalidates=_REVIEW_INVALIDATES, safety=CommandSafety.WORKTREE_MUTATION),
)
