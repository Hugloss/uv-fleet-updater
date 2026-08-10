from __future__ import annotations

from pydantic import BaseModel, Field, computed_field, model_validator

from uv_fleet.core.models.enums import PythonCampaignMode, ReadinessState, ResultFreshness, Verdict
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.models.target import PythonTarget


class PythonCampaignRepository(BaseModel):
    repository: RepositoryIdentity
    current_pin: str | None = None
    requires_python: str | None = None
    automatic_minimum_update: bool = False
    automatic_target_eligible: bool = True
    readiness_state: ReadinessState
    plan_verdict: Verdict | None = None
    plan_freshness: ResultFreshness | None = None

    @computed_field
    @property
    def safe_for_update(self) -> bool:
        return (
            self.automatic_target_eligible
            and self.readiness_state.can_update
            and self.plan_freshness is ResultFreshness.CURRENT
            and self.plan_verdict is Verdict.READY
        )


class PythonCampaignPreview(BaseModel):
    target: PythonTarget
    repositories: list[PythonCampaignRepository] = Field(default_factory=list)
    affected: int = 0
    ready: int = 0
    blocked: int = 0
    safe_for_update: int = 0
    review_required: int = 0

    @model_validator(mode="after")
    def validate_counts(self) -> "PythonCampaignPreview":
        if self.affected != len(self.repositories):
            raise ValueError("Python campaign affected count must match repositories")
        ready = sum(item.readiness_state.can_update for item in self.repositories)
        if self.ready != ready or self.blocked != self.affected - ready:
            raise ValueError("Python campaign readiness counts must derive from repositories")
        if self.safe_for_update != sum(item.safe_for_update for item in self.repositories):
            raise ValueError("Python campaign safe count must derive from current targeted Plan")
        expected_review = (
            sum(not item.automatic_minimum_update for item in self.repositories)
            if self.target.mode is PythonCampaignMode.MINIMUM_SUPPORTED
            else 0
        )
        if self.review_required != expected_review:
            raise ValueError("Python campaign review count must derive from requires-python shape")
        return self
