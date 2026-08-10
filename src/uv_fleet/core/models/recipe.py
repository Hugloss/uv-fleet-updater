from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from uv_fleet.core.models.enums import CommandSafety, UvRecipeId


class UvRecipeSpec(BaseModel):
    capability_id: str
    recipe: UvRecipeId
    label: str
    description: str
    safety: CommandSafety
    parallel_safe: bool = True
    requires_uv_project: bool = True
    produces_security_findings: bool = False
    produces_sbom: bool = False


class SecurityFinding(BaseModel):
    advisory_id: str
    package: str | None = None
    version: str | None = None
    aliases: list[str] = Field(default_factory=list)
    fixed_versions: list[str] = Field(default_factory=list)
    summary: str | None = None


class UvRecipeResult(BaseModel):
    recipe: UvRecipeId
    safety: CommandSafety
    argv: list[str]
    exit_code: int
    output: str = ""
    findings: list[SecurityFinding] = Field(default_factory=list)
    structured_output: dict[str, Any] | list[Any] | None = None
    sbom_component_count: int | None = None
