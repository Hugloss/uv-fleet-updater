from fastapi import APIRouter, Depends

from uv_fleet.api.dependencies import security_service
from uv_fleet.core.models.security import FleetSbomBundle, FleetSecuritySummary
from uv_fleet.services.security import SecurityService

router = APIRouter(prefix="/fleet/security", tags=["fleet"])


@router.get("", response_model=FleetSecuritySummary)
def fleet_security(
    service: SecurityService = Depends(security_service),
) -> FleetSecuritySummary:
    return service.summary()


@router.get("/sbom/{fleet_run_id}", response_model=FleetSbomBundle)
def fleet_sbom(
    fleet_run_id: str,
    service: SecurityService = Depends(security_service),
) -> FleetSbomBundle:
    return service.sbom_bundle(fleet_run_id)
