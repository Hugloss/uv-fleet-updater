from __future__ import annotations

from pydantic import BaseModel, Field, model_validator

from uv_fleet.core.models.enums import RiskLevel
from uv_fleet.core.models.explanation import AutoFixAction, OperationPhase, ReasonCode
from uv_fleet.core.models.repository import RepositoryIdentity


class AttentionRepository(BaseModel):
    repository: RepositoryIdentity
    reason_code: ReasonCode
    phase: OperationPhase
    risk: RiskLevel
    can_auto_fix: bool
    auto_fix_action: AutoFixAction | None = None


class AttentionGroup(BaseModel):
    reason_code: ReasonCode
    phase: OperationPhase
    risk: RiskLevel
    repositories: list[AttentionRepository] = Field(default_factory=list)
    can_auto_fix: bool = False
    auto_fix_action: AutoFixAction | None = None

    @model_validator(mode="after")
    def validate_projection(self) -> "AttentionGroup":
        if not self.repositories:
            raise ValueError("Attention groups cannot be empty")
        if any(item.reason_code is not self.reason_code for item in self.repositories):
            raise ValueError("Attention group repositories must share one reason code")
        if any(item.phase is not self.phase or item.risk is not self.risk for item in self.repositories):
            raise ValueError("Attention group semantics must match repository items")
        auto_actions = {item.auto_fix_action for item in self.repositories if item.can_auto_fix}
        expected_can_fix = len(auto_actions) == 1 and all(item.can_auto_fix for item in self.repositories)
        expected_action = next(iter(auto_actions)) if expected_can_fix else None
        if self.can_auto_fix != expected_can_fix or self.auto_fix_action != expected_action:
            raise ValueError("Attention group auto-fix capability must be derived from its repositories")
        return self


class FleetAttention(BaseModel):
    healthy: int = 0
    action_required: int = 0
    groups: list[AttentionGroup] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_counts(self) -> "FleetAttention":
        count = sum(len(group.repositories) for group in self.groups)
        if self.action_required != count:
            raise ValueError("Fleet attention action_required must equal grouped repository count")
        return self
