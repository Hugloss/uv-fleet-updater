from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.execution import ExecutionCoordinator
from uv_fleet.runtime.journal import Journal
from uv_fleet.runtime.state import LocalState
from uv_fleet.services.capability_executor import CapabilityAdapters, CapabilityExecutor
from uv_fleet.services.discovery import DiscoveryService
from uv_fleet.services.fleet import FleetService
from uv_fleet.services.migration import MigrationService
from uv_fleet.services.repositories import RepositoryService
from uv_fleet.services.run_manager import FleetRunManager


def execution_stack(database: LocalDatabase, journal: Journal, runner: object):
    execution = ExecutionCoordinator.for_database(database)
    executor = CapabilityExecutor(journal, execution, CapabilityAdapters.uniform(runner))
    return execution, executor


def fleet_stack(state: LocalState, runner: object):
    repositories = RepositoryService(state, DiscoveryService())
    execution, executor = execution_stack(state.database, state.journal, runner)
    fleet = FleetService(repositories, state, MigrationService(state))
    manager = FleetRunManager(fleet, executor, state.journal, execution)
    return fleet, manager, executor, execution
