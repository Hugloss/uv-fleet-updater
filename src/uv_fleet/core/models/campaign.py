from __future__ import annotations

from pydantic import BaseModel, Field, computed_field, model_validator

from uv_fleet.core.models.enums import DependencyKind, ReadinessState, ResultFreshness, Verdict
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.models.target import DependencyTarget


class DependencyCampaignRepository(BaseModel):
    repository: RepositoryIdentity
    dependency_kind: DependencyKind
    current_versions: list[str] = Field(default_factory=list)
    readiness_state: ReadinessState
    plan_verdict: Verdict | None = None
    plan_freshness: ResultFreshness | None = None

    @property
    def ready(self) -> bool:
        return self.readiness_state.can_update

    @computed_field
    @property
    def safe_for_update(self) -> bool:
        return (
            self.ready
            and self.plan_freshness is ResultFreshness.CURRENT
            and self.plan_verdict is Verdict.READY
        )


class DependencyCampaignPreview(BaseModel):
    target: DependencyTarget
    repositories: list[DependencyCampaignRepository] = Field(default_factory=list)
    affected: int = 0
    ready: int = 0
    blocked: int = 0
    safe_for_update: int = 0

    @model_validator(mode="after")
    def validate_counts(self) -> "DependencyCampaignPreview":
        if self.affected != len(self.repositories):
            raise ValueError("Campaign affected count must match repository projection")
        ready = sum(item.ready for item in self.repositories)
        if self.ready != ready or self.blocked != self.affected - ready:
            raise ValueError("Campaign readiness counts must be derived from repositories")
        if self.safe_for_update != sum(item.safe_for_update for item in self.repositories):
            raise ValueError("Campaign safe_for_update must be derived from current plan/readiness")
        return self
