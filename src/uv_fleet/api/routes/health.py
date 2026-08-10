from fastapi import APIRouter, Depends

from uv_fleet.api.dependencies import system_health_service
from uv_fleet.core.models.tool_health import SystemHealth
from uv_fleet.services.system_health import SystemHealthService

router = APIRouter(prefix="/health", tags=["health"])


@router.get("", response_model=SystemHealth)
def health(service: SystemHealthService = Depends(system_health_service)) -> SystemHealth:
    return service.inspect()
