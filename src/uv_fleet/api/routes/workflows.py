from fastapi import APIRouter, Depends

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
    return service.replace(workflow_id, request)


@router.delete("/{workflow_id}", status_code=204)
def delete(workflow_id: str, service: WorkflowService = Depends(workflow_service)) -> None:
    service.delete(workflow_id)


@router.post("/{workflow_id}/runs", response_model=WorkflowExecution, status_code=202)
def start(workflow_id: str, service: WorkflowService = Depends(workflow_service)) -> WorkflowExecution:
    return service.start(workflow_id)
