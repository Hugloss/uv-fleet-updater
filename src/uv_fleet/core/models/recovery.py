from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, computed_field


class InvariantSeverity(StrEnum):
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"


class InvariantFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1)
    severity: InvariantSeverity
    message: str = Field(min_length=1)
    repair_kind: str | None = None
    repair_target: str | None = None


class InvariantAudit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    durable_revision: int = Field(ge=0)
    journal_revision: int | None = Field(default=None, ge=0)
    findings: list[InvariantFinding] = Field(default_factory=list)

    @computed_field
    @property
    def healthy(self) -> bool:
        return not any(item.severity is InvariantSeverity.ERROR for item in self.findings)


class RepairAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: str = Field(min_length=1)
    target: str = Field(min_length=1)
    destructive: bool = False
    requires_confirmation: bool = True
    explanation: str = Field(min_length=1)


class RepairPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    findings: list[InvariantFinding] = Field(default_factory=list)
    actions: list[RepairAction] = Field(default_factory=list)
