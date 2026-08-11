from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, computed_field

from uv_fleet.core.models.direct_attempt import DirectOperationAttempt
from uv_fleet.core.models.recovery import InvariantAudit, InvariantFinding, RepairPlan
from uv_fleet.core.time import utc_now
from uv_fleet.core.vocabulary import RuntimeSafetyStatus


class RuntimeSafetyProof(BaseModel):
    """Immutable proof describing whether external-effect admission is currently safe."""

    model_config = ConfigDict(extra="forbid")

    status: RuntimeSafetyStatus
    durable_revision: int | None = Field(default=None, ge=0)
    journal_revision: int | None = Field(default=None, ge=0)
    checked_at: str = Field(default_factory=lambda: utc_now().isoformat())
    findings: list[InvariantFinding] = Field(default_factory=list)

    @computed_field
    @property
    def effects_allowed(self) -> bool:
        return self.status is RuntimeSafetyStatus.PROVEN_SAFE


class RuntimeSafetyAssessment(BaseModel):
    """One self-consistent runtime-safety observation and every answer derived from it."""

    model_config = ConfigDict(extra="forbid")

    proof: RuntimeSafetyProof
    audit: InvariantAudit
    repair_plan: RepairPlan
    unresolved_direct_attempts: list[DirectOperationAttempt] = Field(default_factory=list)

    @property
    def durable_revision(self) -> int | None:
        return self.proof.durable_revision
