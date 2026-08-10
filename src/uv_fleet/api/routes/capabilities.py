from fastapi import APIRouter

from uv_fleet.core.capability_registry import capability_info
from uv_fleet.core.models.capability import CapabilityInfo

router = APIRouter(prefix="/capabilities", tags=["capabilities"])


@router.get("", response_model=list[CapabilityInfo])
def capabilities() -> list[CapabilityInfo]:
    """Return the canonical backend capability registry for UI/discovery clients."""
    return capability_info(fleet_only=True)
