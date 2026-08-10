from fastapi import APIRouter

from uv_fleet.core.capabilities import capability_descriptors
from uv_fleet.core.models.capability import CapabilityDescriptor

router = APIRouter(prefix="/capabilities", tags=["capabilities"])


@router.get("", response_model=list[CapabilityDescriptor])
def capabilities() -> list[CapabilityDescriptor]:
    """Return the canonical backend capability registry for UI/discovery clients."""
    return capability_descriptors(fleet_only=True)
