from pathlib import Path

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from uv_fleet.api.dependencies import location_service
from uv_fleet.services.locations import LocationService

router = APIRouter(prefix="/locations", tags=["locations"])


class LocationRequest(BaseModel):
    path: str


class LocationsResponse(BaseModel):
    locations: list[str]


@router.get("", response_model=LocationsResponse)
def list_locations(service: LocationService = Depends(location_service)) -> LocationsResponse:
    return LocationsResponse(locations=[str(path) for path in service.list()])


@router.post("", response_model=LocationsResponse)
def add_location(
    request: LocationRequest,
    service: LocationService = Depends(location_service),
) -> LocationsResponse:
    locations = service.add(Path(request.path))
    return LocationsResponse(locations=[str(item) for item in locations])


@router.delete("", response_model=LocationsResponse)
def remove_location(
    request: LocationRequest,
    service: LocationService = Depends(location_service),
) -> LocationsResponse:
    locations = service.remove(Path(request.path))
    return LocationsResponse(locations=[str(item) for item in locations])
