from __future__ import annotations

from pydantic import BaseModel, Field, model_validator

from uv_fleet.core.vocabulary import FleetRunOutcome
from uv_fleet.core.models.recipe import UvRecipeSpec


class RecipeFleetStatus(BaseModel):
    spec: UvRecipeSpec
    repositories: int = Field(ge=0)
    successful: int = Field(ge=0)
    needs_attention: int = Field(ge=0)
    stale: int = Field(ge=0)
    not_run: int = Field(ge=0)
    attention_repository_ids: list[str] = Field(default_factory=list)
    stale_repository_ids: list[str] = Field(default_factory=list)
    latest_run_id: str | None = None
    latest_outcome: FleetRunOutcome | None = None

    @model_validator(mode="after")
    def validate_counts(self) -> "RecipeFleetStatus":
        if self.successful + self.needs_attention + self.stale + self.not_run != self.repositories:
            raise ValueError("Recipe fleet counts must partition the included repositories")
        if len(self.attention_repository_ids) != self.needs_attention:
            raise ValueError("Recipe attention IDs must match the attention count")
        if len(self.stale_repository_ids) != self.stale:
            raise ValueError("Recipe stale IDs must match the stale count")
        if (self.latest_run_id is None) != (self.latest_outcome is None):
            raise ValueError("Recipe latest run ID and outcome must appear together")
        return self


class FleetCommandCenter(BaseModel):
    durable_revision: int = Field(ge=0)
    journal_revision: int = Field(ge=0)
    recipes: list[RecipeFleetStatus]
