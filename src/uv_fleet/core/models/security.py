from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from uv_fleet.core.models.repository import RepositoryIdentity


class FleetSecurityFinding(BaseModel):
    advisory_id: str
    package: str | None = None
    aliases: list[str] = Field(default_factory=list)
    fixed_versions: list[str] = Field(default_factory=list)
    summary: str | None = None
    repositories: list[RepositoryIdentity] = Field(default_factory=list)


class FleetSecuritySummary(BaseModel):
    durable_revision: int = Field(ge=0)
    journal_revision: int = Field(ge=0)
    repositories: int = Field(ge=0)
    audited: int = Field(ge=0)
    clean: int = Field(ge=0)
    affected_repositories: int = Field(ge=0)
    stale: int = Field(ge=0)
    findings: list[FleetSecurityFinding] = Field(default_factory=list)
    latest_audit_run_id: str | None = None


class FleetSbomDocument(BaseModel):
    repository: RepositoryIdentity
    operation_id: str
    component_count: int = Field(ge=0)
    document: dict[str, Any]


class FleetSbomBundle(BaseModel):
    fleet_run_id: str
    journal_revision: int = Field(ge=0)
    documents: list[FleetSbomDocument]
