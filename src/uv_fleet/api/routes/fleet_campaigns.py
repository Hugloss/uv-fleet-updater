from fastapi import APIRouter, Depends

from uv_fleet.api.dependencies import campaign_service, dependency_campaign_service
from uv_fleet.core.models.campaign import DependencyCampaignPreview
from uv_fleet.core.models.group_campaign import DependencyGroupCampaignPreview
from uv_fleet.core.models.python_campaign import PythonCampaignPreview
from uv_fleet.core.target_factory import dependency_group_target_from_input, python_target_from_input
from uv_fleet.services.campaigns import CampaignService
from uv_fleet.services.dependencies import DependencyCampaignService

router = APIRouter(prefix="/fleet/campaigns", tags=["fleet"])


@router.get("/dependency/{package}", response_model=DependencyCampaignPreview)
def dependency_campaign_preview(
    package: str,
    service: DependencyCampaignService = Depends(dependency_campaign_service),
) -> DependencyCampaignPreview:
    return service.preview(package)


@router.get("/python/{version}", response_model=PythonCampaignPreview)
def python_campaign_preview(
    version: str,
    minimum_supported: bool = False,
    service: CampaignService = Depends(campaign_service),
) -> PythonCampaignPreview:
    return service.python_preview(
        python_target_from_input(version, minimum_supported=minimum_supported)
    )


@router.get("/group/{group}", response_model=DependencyGroupCampaignPreview)
def dependency_group_campaign_preview(
    group: str,
    service: CampaignService = Depends(campaign_service),
) -> DependencyGroupCampaignPreview:
    return service.group_preview(dependency_group_target_from_input(group))
