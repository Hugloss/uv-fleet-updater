from pydantic import BaseModel

from uv_fleet.core.vocabulary import SystemHealthStatus, ToolHealthReason, ToolStatus
from uv_fleet.core.models.runtime_safety import RuntimeSafetyProof
from uv_fleet.core.models.background import BackgroundFailure


class ToolHealth(BaseModel):
    name: str
    status: ToolStatus
    required: bool
    version: str | None = None
    reason_code: ToolHealthReason = ToolHealthReason.NONE
    detail: str | None = None


class SystemHealth(BaseModel):
    status: SystemHealthStatus
    tools: list[ToolHealth]
    runtime_safety: RuntimeSafetyProof
    background_failures: list[BackgroundFailure]
