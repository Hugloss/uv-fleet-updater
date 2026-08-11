from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from uv_fleet.core.models.direct_attempt import DirectOperationAttempt
from uv_fleet.core.models.recovery import InvariantAudit, RepairPlan
from uv_fleet.core.models.runtime_safety import RuntimeSafetyProof


class RecoveryStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")

    unresolved_direct_attempts: list[DirectOperationAttempt] = Field(default_factory=list)
    invariants: InvariantAudit
    repair_plan: RepairPlan
    runtime_safety: RuntimeSafetyProof
