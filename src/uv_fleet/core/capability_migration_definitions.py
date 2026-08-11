from __future__ import annotations

from uv_fleet.core.capability_model import CapabilityDefinition, CapabilityRunnerKind, CapabilityTargetSelector
from uv_fleet.core.models.capability import CapabilityTargetKind
from uv_fleet.core.vocabulary import CommandSafety, OperationAction

_ADOPT_INVALIDATES = frozenset({
    OperationAction.INIT,
    OperationAction.PLAN,
    OperationAction.UPDATE,
    OperationAction.VERIFY,
    OperationAction.PREPARE_REVIEW,
})

MIGRATION_CAPABILITIES: tuple[CapabilityDefinition, ...] = (
    CapabilityDefinition(
        capability_id="adopt-uv",
        action=OperationAction.ADOPT_UV,
        label="Adopt UV",
        description="Migrate a safely supported Python repository to UV and prepare it for review.",
        runner_kind=CapabilityRunnerKind.MIGRATION,
        target_kind=CapabilityTargetKind.MIGRATION,
        selector=CapabilityTargetSelector.MIGRATION_SAFE,
        parallel_safe=False,
        requires_uv_project=False,
        invalidates=_ADOPT_INVALIDATES,
        safety=CommandSafety.WORKTREE_MUTATION,
    ),
)
