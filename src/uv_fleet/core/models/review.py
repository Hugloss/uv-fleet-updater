from __future__ import annotations

from pydantic import BaseModel, Field

from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.models.target import OperationTarget


class ReviewPreparation(BaseModel):
    update_fleet_run_id: str
    target: OperationTarget | None = None
    repositories: list[RepositoryIdentity] = Field(default_factory=list)
