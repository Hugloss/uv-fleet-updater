from functools import lru_cache

from uv_fleet.application import ApplicationRuntime
from uv_fleet.services.campaigns import CampaignService
from uv_fleet.services.command_center import CommandCenterService
from uv_fleet.services.dependencies import DependencyCampaignService
from uv_fleet.services.filesystem import FilesystemService
from uv_fleet.services.fleet import FleetService
from uv_fleet.services.locations import LocationService
from uv_fleet.services.migration import MigrationService
from uv_fleet.services.repositories import RepositoryService
from uv_fleet.services.run_manager import FleetRunManager
from uv_fleet.services.security import SecurityService
from uv_fleet.services.system_health import SystemHealthService
from uv_fleet.services.recovery import RecoveryService
from uv_fleet.services.workflows import WorkflowService


@lru_cache
def application() -> ApplicationRuntime:
    return ApplicationRuntime.build()


def filesystem_service() -> FilesystemService:
    return application().filesystem


def location_service() -> LocationService:
    return application().locations


def repository_service() -> RepositoryService:
    return application().repositories


def campaign_service() -> CampaignService:
    return application().campaigns


def dependency_campaign_service() -> DependencyCampaignService:
    return application().dependency_campaigns


def migration_service() -> MigrationService:
    return application().migration


def command_center_service() -> CommandCenterService:
    return application().command_center


def security_service() -> SecurityService:
    return application().security


def fleet_service() -> FleetService:
    return application().fleet


def run_manager() -> FleetRunManager:
    return application().runs


def system_health_service() -> SystemHealthService:
    return application().system_health


def workflow_service() -> WorkflowService:
    return application().workflows


def recovery_service() -> RecoveryService:
    return application().recovery
