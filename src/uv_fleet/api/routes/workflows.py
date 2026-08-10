from fastapi import APIRouter, Depends, HTTPException

from uv_fleet.api.dependencies import workflow_service
from uv_fleet.core.models.workflow import WorkflowCatalog, WorkflowCreate, WorkflowDefinition, WorkflowExecution
from uv_fleet.services.workflows import WorkflowService

router = APIRouter(prefix="/workflows", tags=["workflows"])


@router.get("", response_model=WorkflowCatalog)
def catalog(service: WorkflowService = Depends(workflow_service)) -> WorkflowCatalog:
    return service.catalog()


@router.get("/templates/daily-health", response_model=WorkflowCreate)
def daily_health_template(service: WorkflowService = Depends(workflow_service)) -> WorkflowCreate:
    return service.template_daily_health()


@router.post("", response_model=WorkflowDefinition, status_code=201)
def create(request: WorkflowCreate, service: WorkflowService = Depends(workflow_service)) -> WorkflowDefinition:
    return service.create(request)


@router.put("/{workflow_id}", response_model=WorkflowDefinition)
def replace(workflow_id: str, request: WorkflowCreate, service: WorkflowService = Depends(workflow_service)) -> WorkflowDefinition:
    try:
        return service.replace(workflow_id, request)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/{workflow_id}", status_code=204)
def delete(workflow_id: str, service: WorkflowService = Depends(workflow_service)) -> None:
    try:
        service.delete(workflow_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{workflow_id}/runs", response_model=WorkflowExecution, status_code=202)
def start(workflow_id: str, service: WorkflowService = Depends(workflow_service)) -> WorkflowExecution:
    try:
        return service.start(workflow_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
