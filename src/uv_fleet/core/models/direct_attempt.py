from __future__ import annotations

from pathlib import Path

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from uv_fleet.core.models.provenance import RepositoryStateFingerprint
from uv_fleet.core.models.reconciliation import RepositoryReconciliation
from uv_fleet.core.models.target import OperationTarget
from uv_fleet.core.effect_attempts import quarantines_repository, retry_safe
from uv_fleet.core.vocabulary import CommandSafety, EffectAttemptStatus, OperationAction


class DirectOperationAttempt(BaseModel):
    """Durable pre-effect claim and recovery state for one direct operation."""

    model_config = ConfigDict(extra="forbid")

    operation_id: str
    repository_id: str
    repository_path: Path
    action: OperationAction
    target: OperationTarget | None = None
    safety: CommandSafety
    status: EffectAttemptStatus
    baseline: RepositoryStateFingerprint
    reconciliation: RepositoryReconciliation | None = None
    record_version: int = Field(default=0, ge=0)
    started_at: AwareDatetime
    resolved_at: AwareDatetime | None = None
    note: str | None = None

    @property
    def quarantines_repository(self) -> bool:
        return quarantines_repository(self.status, self.safety)

    @property
    def retry_safe(self) -> bool:
        return retry_safe(self.status)
