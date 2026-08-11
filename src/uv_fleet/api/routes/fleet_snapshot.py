from fastapi import APIRouter, Depends

from uv_fleet.api.dependencies import fleet_service
from uv_fleet.core.models.fleet import FleetSnapshot
from uv_fleet.services.fleet import FleetService

router = APIRouter(prefix="/fleet", tags=["fleet"])


@router.get("", response_model=FleetSnapshot)
def snapshot(service: FleetService = Depends(fleet_service)) -> FleetSnapshot:
    return service.snapshot()
