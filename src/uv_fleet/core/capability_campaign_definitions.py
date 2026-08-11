from __future__ import annotations

from uv_fleet.core.capability_model import (
    CapabilityDefinition,
    CapabilityPrerequisite,
    CapabilityRunnerKind,
    CapabilityTargetSelector,
)
from uv_fleet.core.models.capability import CapabilityTargetKind
from uv_fleet.core.vocabulary import CommandSafety, OperationAction

_UPDATE_INVALIDATES = frozenset({OperationAction.INIT, OperationAction.PLAN, OperationAction.VERIFY})
_REVIEW_INVALIDATES = frozenset({OperationAction.INIT, OperationAction.PLAN, OperationAction.VERIFY})


def _campaign(
    capability_id: str,
    action: OperationAction,
    label: str,
    description: str,
    target_kind: CapabilityTargetKind,
    selector: CapabilityTargetSelector,
    *,
    parallel_safe: bool = False,
    requires_ready_init: bool = False,
    prerequisites: tuple[CapabilityPrerequisite, ...] = (),
    invalidates: frozenset[OperationAction] = frozenset(),
    safety: CommandSafety,
) -> CapabilityDefinition:
    return CapabilityDefinition(
        capability_id=capability_id,
        action=action,
        label=label,
        description=description,
        runner_kind=CapabilityRunnerKind.CAMPAIGN,
        target_kind=target_kind,
        selector=selector,
        parallel_safe=parallel_safe,
        requires_ready_init=requires_ready_init,
        prerequisites=prerequisites,
        invalidates=invalidates,
        safety=safety,
    )


CAMPAIGN_CAPABILITIES: tuple[CapabilityDefinition, ...] = (
    _campaign("python-plan", OperationAction.PLAN, "Plan Python runtime", "Check one Python runtime upgrade across eligible repositories.", CapabilityTargetKind.PYTHON, CapabilityTargetSelector.PYTHON_PROJECT, parallel_safe=True, requires_ready_init=True, prerequisites=(CapabilityPrerequisite.READY_INIT,), safety=CommandSafety.READ_ONLY),
    _campaign("python-update", OperationAction.UPDATE, "Update Python runtime", "Apply one previously planned Python runtime upgrade.", CapabilityTargetKind.PYTHON, CapabilityTargetSelector.PYTHON_PROJECT, requires_ready_init=True, prerequisites=(CapabilityPrerequisite.READY_INIT, CapabilityPrerequisite.CURRENT_PLAN), invalidates=_UPDATE_INVALIDATES, safety=CommandSafety.WORKTREE_MUTATION),
    _campaign("python-prepare-review", OperationAction.PREPARE_REVIEW, "Prepare Python review", "Create a local review branch and commit for a verified Python runtime upgrade.", CapabilityTargetKind.PYTHON, CapabilityTargetSelector.REVIEW_READY, invalidates=_REVIEW_INVALIDATES, safety=CommandSafety.WORKTREE_MUTATION),
    _campaign("group-plan", OperationAction.PLAN, "Plan dependency group", "Plan upgrades for one UV dependency group across repositories that declare it.", CapabilityTargetKind.DEPENDENCY_GROUP, CapabilityTargetSelector.DEPENDENCY_GROUP_USAGE, parallel_safe=True, requires_ready_init=True, prerequisites=(CapabilityPrerequisite.READY_INIT,), safety=CommandSafety.READ_ONLY),
    _campaign("group-update", OperationAction.UPDATE, "Update dependency group", "Apply one previously planned UV dependency-group upgrade.", CapabilityTargetKind.DEPENDENCY_GROUP, CapabilityTargetSelector.DEPENDENCY_GROUP_USAGE, requires_ready_init=True, prerequisites=(CapabilityPrerequisite.READY_INIT, CapabilityPrerequisite.CURRENT_PLAN), invalidates=_UPDATE_INVALIDATES, safety=CommandSafety.WORKTREE_MUTATION),
    _campaign("group-prepare-review", OperationAction.PREPARE_REVIEW, "Prepare group review", "Create a local review branch and commit for a verified dependency-group upgrade.", CapabilityTargetKind.DEPENDENCY_GROUP, CapabilityTargetSelector.REVIEW_READY, invalidates=_REVIEW_INVALIDATES, safety=CommandSafety.WORKTREE_MUTATION),
)
