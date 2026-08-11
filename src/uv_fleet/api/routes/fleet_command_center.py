from fastapi import APIRouter, Depends

from uv_fleet.api.dependencies import command_center_service
from uv_fleet.core.models.command_center import FleetCommandCenter
from uv_fleet.services.command_center import CommandCenterService

router = APIRouter(prefix="/fleet", tags=["fleet"])


@router.get("/recipes", response_model=FleetCommandCenter)
def fleet_command_center(
    service: CommandCenterService = Depends(command_center_service),
) -> FleetCommandCenter:
    return service.status()
