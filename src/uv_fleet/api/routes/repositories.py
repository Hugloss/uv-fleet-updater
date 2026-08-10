from fastapi import APIRouter, Depends, HTTPException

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
    try:
        return service.exclude(request.repository, request.reason)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/include", response_model=RepositoryCatalogEntry)
def include_repository(
    request: IncludeRepositoryRequest,
    service: RepositoryService = Depends(repository_service),
) -> RepositoryCatalogEntry:
    try:
        return service.include(request.repository)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
