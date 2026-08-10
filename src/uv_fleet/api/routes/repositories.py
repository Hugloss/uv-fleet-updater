from fastapi import APIRouter, Depends

from uv_fleet.api.dependencies import repository_service
from uv_fleet.api.schemas.repositories import (
    ExcludeRepositoryRequest,
    ExclusionRecord,
    IncludeRepositoryRequest,
)
from uv_fleet.core.models.repository import RepositoryCatalogEntry
from uv_fleet.services.repositories import RepositoryService

router = APIRouter(prefix="/repositories", tags=["repositories"])


@router.get("", response_model=list[RepositoryCatalogEntry])
def repositories(service: RepositoryService = Depends(repository_service)) -> list[RepositoryCatalogEntry]:
    return service.list()


@router.get("/exclusions", response_model=list[ExclusionRecord])
def exclusions(service: RepositoryService = Depends(repository_service)) -> list[dict[str, str]]:
    return service.exclusions()


@router.post("/exclude", response_model=RepositoryCatalogEntry)
def exclude_repository(
    request: ExcludeRepositoryRequest,
    service: RepositoryService = Depends(repository_service),
) -> RepositoryCatalogEntry:
    return service.exclude(request.repository, request.reason)


@router.post("/include", response_model=RepositoryCatalogEntry)
def include_repository(
    request: IncludeRepositoryRequest,
    service: RepositoryService = Depends(repository_service),
) -> RepositoryCatalogEntry:
    return service.include(request.repository)
