from functools import lru_cache

from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.execution import ExecutionCoordinator, RunExecutionSupervisor
from uv_fleet.runtime.journal import Journal
from uv_fleet.runtime.state import LocalState
from uv_fleet.runtime.workflows import WorkflowStore
from uv_fleet.services.campaigns import CampaignService
from uv_fleet.services.capability_executor import CapabilityExecutor
from uv_fleet.services.command_center import CommandCenterService
from uv_fleet.services.dependencies import DependencyCampaignService
from uv_fleet.services.discovery import DiscoveryService
from uv_fleet.services.filesystem import FilesystemService
from uv_fleet.services.fleet import FleetService
from uv_fleet.services.locations import LocationService
from uv_fleet.services.migration import MigrationService
from uv_fleet.services.repositories import RepositoryService
from uv_fleet.services.run_manager import FleetRunManager
from uv_fleet.services.security import SecurityService
from uv_fleet.services.system_health import SystemHealthService
from uv_fleet.services.workflows import WorkflowScheduler, WorkflowService


@lru_cache
def local_database() -> LocalDatabase:
    return LocalDatabase()


@lru_cache
def local_state() -> LocalState:
    state = LocalState(local_database())
    state.recover_interrupted_run()
    return state


@lru_cache
def journal() -> Journal:
    return local_state().journal


@lru_cache
def execution_coordinator() -> ExecutionCoordinator:
    return ExecutionCoordinator.for_database(local_database())


@lru_cache
def run_execution_supervisor() -> RunExecutionSupervisor:
    return RunExecutionSupervisor()


@lru_cache
def capability_executor() -> CapabilityExecutor:
    return CapabilityExecutor(journal(), execution_coordinator())


@lru_cache
def filesystem_service() -> FilesystemService:
    return FilesystemService()


@lru_cache
def location_service() -> LocationService:
    return LocationService(local_state())


@lru_cache
def discovery_service() -> DiscoveryService:
    return DiscoveryService()


@lru_cache
def repository_service() -> RepositoryService:
    return RepositoryService(local_state(), discovery_service())


@lru_cache
def campaign_service() -> CampaignService:
    return CampaignService(repository_service(), local_state())


@lru_cache
def dependency_campaign_service() -> DependencyCampaignService:
    return DependencyCampaignService(repository_service(), local_state())


@lru_cache
def migration_service() -> MigrationService:
    return MigrationService(local_state())


@lru_cache
def command_center_service() -> CommandCenterService:
    return CommandCenterService(repository_service(), local_state())


@lru_cache
def security_service() -> SecurityService:
    return SecurityService(repository_service(), local_state())


@lru_cache
def fleet_service() -> FleetService:
    return FleetService(repository_service(), local_state(), migration_service())


@lru_cache
def run_manager() -> FleetRunManager:
    return FleetRunManager(
        fleet_service(),
        capability_executor(),
        journal(),
        execution_coordinator(),
        run_execution_supervisor(),
    )


@lru_cache
def system_health_service() -> SystemHealthService:
    return SystemHealthService()


@lru_cache
def workflow_store() -> WorkflowStore:
    return WorkflowStore(local_database())


@lru_cache
def workflow_service() -> WorkflowService:
    return WorkflowService(workflow_store(), run_manager())


@lru_cache
def workflow_scheduler() -> WorkflowScheduler:
    return WorkflowScheduler(workflow_service())
