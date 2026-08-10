from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel

from uv_fleet.core.models.enums import CommandSafety, OperationAction, UvRecipeId


class CapabilityTargetKind(StrEnum):
    NONE = "NONE"
    DEPENDENCY = "DEPENDENCY"
    RECIPE = "RECIPE"
    MIGRATION = "MIGRATION"
    PYTHON = "PYTHON"
    DEPENDENCY_GROUP = "DEPENDENCY_GROUP"


class CapabilityDescriptor(BaseModel):
    """Public, immutable description of one supported execution capability."""

    capability_id: str
    action: OperationAction
    label: str
    description: str
    target_kind: CapabilityTargetKind
    fleet_supported: bool
    parallel_safe: bool
    requires_uv_project: bool
    requires_ready_init: bool
    safety: CommandSafety | None = None
    recipe: UvRecipeId | None = None
    user_configurable: bool = False
    produces_security_findings: bool = False
    produces_sbom: bool = False
