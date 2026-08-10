from pydantic import BaseModel

from uv_fleet.core.models.enums import SystemHealthStatus, ToolHealthReason, ToolStatus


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
