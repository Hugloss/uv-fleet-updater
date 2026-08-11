from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, computed_field

from uv_fleet.core.models.recovery import InvariantFinding
from uv_fleet.core.time import utc_now
from uv_fleet.core.vocabulary import RuntimeSafetyStatus


class RuntimeSafetyProof(BaseModel):
    """Immutable proof describing whether external-effect admission is currently safe."""

    model_config = ConfigDict(extra="forbid")

    status: RuntimeSafetyStatus
    state_revision: int | None = Field(default=None, ge=0)
    journal_revision: int | None = Field(default=None, ge=0)
    checked_at: str = Field(default_factory=lambda: utc_now().isoformat())
    findings: list[InvariantFinding] = Field(default_factory=list)

    @computed_field
    @property
    def effects_allowed(self) -> bool:
        return self.status is RuntimeSafetyStatus.PROVEN_SAFE
