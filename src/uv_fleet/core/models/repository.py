from pathlib import Path
from typing import Any

from pydantic import AwareDatetime, BaseModel, model_validator

from uv_fleet.core.identity import canonical_repository_path, repository_id
from uv_fleet.core.models.enums import FleetScope


class RepositoryIdentity(BaseModel):
    repository_id: str
    name: str
    path: Path

    @model_validator(mode="before")
    @classmethod
    def normalize_identity(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return value
        data = dict(value)
        if "path" in data:
            canonical = canonical_repository_path(data["path"])
            data["path"] = canonical
            data.setdefault("name", canonical.name)
            data.setdefault("repository_id", repository_id(canonical))
        return data

    @model_validator(mode="after")
    def validate_repository_id(self) -> "RepositoryIdentity":
        expected = repository_id(self.path)
        if self.repository_id != expected:
            raise ValueError("RepositoryIdentity repository_id must match its canonical path")
        return self


class RepositoryCatalogEntry(BaseModel):
    """Discovery + scope only. Readiness and Git facts come from operation results."""

    repository: RepositoryIdentity
    scope: FleetScope = FleetScope.INCLUDED
    exclusion_reason: str | None = None
    excluded_at: AwareDatetime | None = None
