from fastapi import APIRouter, Depends, Query

from uv_fleet.api.dependencies import run_manager
from uv_fleet.api.schemas.fleet import FleetRunRequest
from uv_fleet.core.models.run import (
    FleetRunDetail,
    FleetRunEventBatch,
    FleetRunHistoryPage,
    FleetRunState,
)
from uv_fleet.services.run_manager import FleetRunManager

router = APIRouter(prefix="/fleet/runs", tags=["fleet"])


@router.get("", response_model=FleetRunHistoryPage)
def fleet_run_history(
    limit: int = Query(default=20, ge=1, le=100),
    before_revision: int | None = Query(default=None, ge=1),
    manager: FleetRunManager = Depends(run_manager),
) -> FleetRunHistoryPage:
    return manager.history(limit=limit, before_revision=before_revision)


@router.post("", response_model=FleetRunState, status_code=202)
def start_fleet_run(
    request: FleetRunRequest,
    manager: FleetRunManager = Depends(run_manager),
) -> FleetRunState:
    return manager.start(
        request.action,
        target=request.target,
        repository_ids=set(request.repository_ids) if request.repository_ids is not None else None,
    )


@router.post("/{fleet_run_id}/cancel", response_model=FleetRunState, status_code=202)
def cancel_fleet_run(
    fleet_run_id: str,
    manager: FleetRunManager = Depends(run_manager),
) -> FleetRunState:
    return manager.cancel(fleet_run_id)


@router.get("/{fleet_run_id}", response_model=FleetRunDetail)
def get_fleet_run(
    fleet_run_id: str,
    manager: FleetRunManager = Depends(run_manager),
) -> FleetRunDetail:
    return manager.get(fleet_run_id)


@router.get("/{fleet_run_id}/events", response_model=FleetRunEventBatch)
def fleet_run_events(
    fleet_run_id: str,
    after: int = Query(default=0, ge=0),
    manager: FleetRunManager = Depends(run_manager),
) -> FleetRunEventBatch:
    return manager.events(fleet_run_id, after)
