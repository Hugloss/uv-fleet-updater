from __future__ import annotations

from pydantic import BaseModel, Field, computed_field, model_validator

from uv_fleet.core.models.enums import ReadinessState, ResultFreshness, Verdict
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.models.target import DependencyGroupTarget


class DependencyGroupRepository(BaseModel):
    repository: RepositoryIdentity
    packages: list[str] = Field(default_factory=list)
    readiness_state: ReadinessState
    plan_verdict: Verdict | None = None
    plan_freshness: ResultFreshness | None = None

    @computed_field
    @property
    def safe_for_update(self) -> bool:
        return (
            self.readiness_state.can_update
            and self.plan_freshness is ResultFreshness.CURRENT
            and self.plan_verdict is Verdict.READY
        )


class DependencyGroupCampaignPreview(BaseModel):
    target: DependencyGroupTarget
    repositories: list[DependencyGroupRepository] = Field(default_factory=list)
    affected: int = 0
    ready: int = 0
    blocked: int = 0
    safe_for_update: int = 0

    @model_validator(mode="after")
    def validate_counts(self) -> "DependencyGroupCampaignPreview":
        if self.affected != len(self.repositories):
            raise ValueError("Dependency group affected count must match repositories")
        ready = sum(item.readiness_state.can_update for item in self.repositories)
        if self.ready != ready or self.blocked != self.affected - ready:
            raise ValueError("Dependency-group readiness counts must derive from repositories")
        if self.safe_for_update != sum(item.safe_for_update for item in self.repositories):
            raise ValueError("Dependency-group safe count must derive from current targeted Plan")
        return self
