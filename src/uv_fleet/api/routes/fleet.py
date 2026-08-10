from fastapi import APIRouter, Depends, HTTPException, Query

from uv_fleet.api.dependencies import (
    campaign_service,
    command_center_service,
    dependency_campaign_service,
    fleet_service,
    migration_service,
    run_manager,
    security_service,
)
from uv_fleet.api.errors import problem
from uv_fleet.api.schemas.fleet import FleetRunRequest
from uv_fleet.core.models.campaign import DependencyCampaignPreview
from uv_fleet.core.models.group_campaign import DependencyGroupCampaignPreview
from uv_fleet.core.models.python_campaign import PythonCampaignPreview
from uv_fleet.core.models.target import DependencyGroupTarget, PythonTarget
from uv_fleet.core.models.command_center import FleetCommandCenter
from uv_fleet.core.models.migration import AdoptUvPreview
from uv_fleet.core.models.security import FleetSbomBundle, FleetSecuritySummary
from uv_fleet.core.models.fleet import FleetSnapshot
from uv_fleet.core.models.run import (
    FleetRunDetail,
    FleetRunEventBatch,
    FleetRunHistoryPage,
    FleetRunState,
)
from uv_fleet.services.dependencies import DependencyCampaignService
from uv_fleet.services.campaigns import CampaignService
from uv_fleet.services.command_center import CommandCenterService
from uv_fleet.services.migration import MigrationService
from uv_fleet.services.security import SecurityService
from uv_fleet.services.fleet import FleetService
from uv_fleet.services.run_manager import FleetRunManager

router = APIRouter(prefix="/fleet", tags=["fleet"])


@router.get("", response_model=FleetSnapshot)
def snapshot(service: FleetService = Depends(fleet_service)) -> FleetSnapshot:
    return service.snapshot()


@router.get("/campaigns/dependency/{package}", response_model=DependencyCampaignPreview)
def dependency_campaign_preview(
    package: str,
    service: DependencyCampaignService = Depends(dependency_campaign_service),
) -> DependencyCampaignPreview:
    try:
        return service.preview(package)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/campaigns/python/{version}", response_model=PythonCampaignPreview)
def python_campaign_preview(
    version: str,
    minimum_supported: bool = False,
    service: CampaignService = Depends(campaign_service),
) -> PythonCampaignPreview:
    from uv_fleet.core.vocabulary import PythonCampaignMode
    try:
        return service.python_preview(
            PythonTarget(
                version=version,
                mode=(PythonCampaignMode.MINIMUM_SUPPORTED if minimum_supported else PythonCampaignMode.DEVELOPMENT),
            )
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/campaigns/group/{group}", response_model=DependencyGroupCampaignPreview)
def dependency_group_campaign_preview(
    group: str,
    service: CampaignService = Depends(campaign_service),
) -> DependencyGroupCampaignPreview:
    try:
        return service.group_preview(DependencyGroupTarget(group=group))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/recipes", response_model=FleetCommandCenter)
def fleet_command_center(
    service: CommandCenterService = Depends(command_center_service),
) -> FleetCommandCenter:
    return service.status()


@router.get("/security", response_model=FleetSecuritySummary)
def fleet_security(
    service: SecurityService = Depends(security_service),
) -> FleetSecuritySummary:
    return service.summary()


@router.get("/security/sbom/{fleet_run_id}", response_model=FleetSbomBundle)
def fleet_sbom(
    fleet_run_id: str,
    service: SecurityService = Depends(security_service),
) -> FleetSbomBundle:
    try:
        return service.sbom_bundle(fleet_run_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/adopt-uv", response_model=AdoptUvPreview)
def adopt_uv_preview(
    service: MigrationService = Depends(migration_service),
) -> AdoptUvPreview:
    return service.preview()


@router.get("/runs", response_model=FleetRunHistoryPage)
def fleet_run_history(
    limit: int = Query(default=20, ge=1, le=100),
    before_revision: int | None = Query(default=None, ge=1),
    manager: FleetRunManager = Depends(run_manager),
) -> FleetRunHistoryPage:
    return manager.history(limit=limit, before_revision=before_revision)


@router.post("/runs", response_model=FleetRunState, status_code=202)
def start_fleet_run(
    request: FleetRunRequest,
    manager: FleetRunManager = Depends(run_manager),
) -> FleetRunState:
    try:
        return manager.start(
            request.action,
            target=request.target,
            repository_ids=set(request.repository_ids) if request.repository_ids is not None else None,
        )
    except ValueError as exc:
        busy = "already" in str(exc).lower() or "active" in str(exc).lower()
        raise problem(
            "EXECUTION_BUSY" if busy else "RUN_ADMISSION_REJECTED",
            str(exc),
            status_code=409 if busy else 400,
            retryable=busy,
        ) from exc


@router.post("/runs/{fleet_run_id}/cancel", response_model=FleetRunState, status_code=202)
def cancel_fleet_run(
    fleet_run_id: str,
    manager: FleetRunManager = Depends(run_manager),
) -> FleetRunState:
    try:
        return manager.cancel(fleet_run_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise problem("RUN_NOT_CANCELLABLE", str(exc), status_code=409) from exc

@router.get("/runs/{fleet_run_id}", response_model=FleetRunDetail)
def get_fleet_run(
    fleet_run_id: str,
    manager: FleetRunManager = Depends(run_manager),
) -> FleetRunDetail:
    try:
        return manager.get(fleet_run_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/runs/{fleet_run_id}/events", response_model=FleetRunEventBatch)
def fleet_run_events(
    fleet_run_id: str,
    after: int = Query(default=0, ge=0),
    manager: FleetRunManager = Depends(run_manager),
) -> FleetRunEventBatch:
    try:
        return manager.events(fleet_run_id, after)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
