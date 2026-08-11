from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from uv_fleet.api.dependencies import recovery_service
from uv_fleet.core.models.direct_attempt import DirectOperationAttempt
from uv_fleet.core.models.recovery_status import RecoveryStatus
from uv_fleet.services.recovery import RecoveryService

router = APIRouter(prefix="/recovery", tags=["recovery"])


class RecoveryAcknowledgeRequest(BaseModel):
    note: str = Field(default="Inspected manually", min_length=1, max_length=500)


@router.get("", response_model=RecoveryStatus)
def recovery_status(service: RecoveryService = Depends(recovery_service)) -> RecoveryStatus:
    return service.status()


@router.post("/direct-attempts/{operation_id}/reconcile", response_model=DirectOperationAttempt)
def reconcile_direct_attempt(
    operation_id: str,
    service: RecoveryService = Depends(recovery_service),
) -> DirectOperationAttempt:
    return service.reconcile(operation_id)


@router.post("/direct-attempts/{operation_id}/acknowledge", response_model=DirectOperationAttempt)
def acknowledge_direct_attempt(
    operation_id: str,
    request: RecoveryAcknowledgeRequest,
    service: RecoveryService = Depends(recovery_service),
) -> DirectOperationAttempt:
    return service.acknowledge(operation_id, note=request.note)
