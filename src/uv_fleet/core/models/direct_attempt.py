from __future__ import annotations

from pathlib import Path

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from uv_fleet.core.models.provenance import RepositoryStateFingerprint
from uv_fleet.core.models.reconciliation import RepositoryReconciliation
from uv_fleet.core.models.target import OperationTarget
from uv_fleet.core.vocabulary import CommandSafety, DirectAttemptStatus, OperationAction


class DirectOperationAttempt(BaseModel):
    """Durable pre-effect claim and recovery state for one direct operation."""

    model_config = ConfigDict(extra="forbid")

    operation_id: str
    repository_id: str
    repository_path: Path
    action: OperationAction
    target: OperationTarget | None = None
    safety: CommandSafety
    status: DirectAttemptStatus
    baseline: RepositoryStateFingerprint
    reconciliation: RepositoryReconciliation | None = None
    state_revision: int = Field(default=0, ge=0)
    started_at: AwareDatetime
    resolved_at: AwareDatetime | None = None
    note: str | None = None

    @property
    def quarantines_repository(self) -> bool:
        return (
            self.safety is not CommandSafety.READ_ONLY
            and self.status
            in {
                DirectAttemptStatus.OUTCOME_UNKNOWN,
                DirectAttemptStatus.RECONCILING,
                DirectAttemptStatus.PARTIALLY_APPLIED,
                DirectAttemptStatus.INDETERMINATE,
            }
        )

    @property
    def retry_safe(self) -> bool:
        return self.status is DirectAttemptStatus.CONFIRMED_NOT_APPLIED
