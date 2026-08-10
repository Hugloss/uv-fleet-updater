from __future__ import annotations

from pydantic import BaseModel, Field

from uv_fleet.core.models.enums import MigrationReadiness, MigrationSource
from uv_fleet.core.models.repository import RepositoryIdentity


class MigrationCandidate(BaseModel):
    repository: RepositoryIdentity
    source: MigrationSource
    readiness: MigrationReadiness
    reasons: list[str] = Field(default_factory=list)
    source_files: list[str] = Field(default_factory=list)


class AdoptUvPreview(BaseModel):
    repositories: list[MigrationCandidate] = Field(default_factory=list)
    discovered: int = 0
    already_uv: int = 0
    safe_automatic: int = 0
    review_required: int = 0
    unsupported: int = 0


class MigrationResult(BaseModel):
    source: MigrationSource
    readiness: MigrationReadiness
    created_files: list[str] = Field(default_factory=list)
    changed_files: list[str] = Field(default_factory=list)
    validation_steps: list[str] = Field(default_factory=list)
    branch: str | None = None
    commit: str | None = None
