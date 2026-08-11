from fastapi import APIRouter, Depends

from uv_fleet.api.dependencies import migration_service
from uv_fleet.core.models.migration import AdoptUvPreview
from uv_fleet.services.migration import MigrationService

router = APIRouter(prefix="/fleet", tags=["fleet"])


@router.get("/adopt-uv", response_model=AdoptUvPreview)
def adopt_uv_preview(
    service: MigrationService = Depends(migration_service),
) -> AdoptUvPreview:
    return service.preview()
