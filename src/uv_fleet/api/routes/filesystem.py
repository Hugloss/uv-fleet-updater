from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException

from uv_fleet.api.dependencies import filesystem_service
from uv_fleet.services.filesystem import FilesystemService

router = APIRouter(prefix="/filesystem", tags=["filesystem"])


class BrowseResponse(BaseModel):
    path: str
    parent: str | None
    directories: list[str]


@router.get("/browse", response_model=BrowseResponse)
def browse(
    path: str | None = None,
    service: FilesystemService = Depends(filesystem_service),
) -> BrowseResponse:
    try:
        current, directories = service.browse(path)
    except (OSError, NotADirectoryError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    parent = None if current.parent == current else str(current.parent)
    return BrowseResponse(path=str(current), parent=parent, directories=[str(item) for item in directories])
