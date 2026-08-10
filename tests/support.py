from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from uv_fleet.core.ports.capability_adapter import CapabilityExecutionRequest
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.execution import ExecutionCoordinator
from uv_fleet.runtime.journal import Journal
from uv_fleet.runtime.state import LocalState
from uv_fleet.services.capability_executor import CapabilityExecutor
from uv_fleet.services.discovery import DiscoveryService
from uv_fleet.services.fleet import FleetService
from uv_fleet.services.migration import MigrationService
from uv_fleet.services.repositories import RepositoryService
from uv_fleet.services.run_manager import FleetRunManager


@dataclass(slots=True)
class RunnerAdapterStub:
    runner: Any

    def execute(self, request: CapabilityExecutionRequest):
        kwargs: dict[str, object] = {
            "fleet_run_id": request.fleet_run_id,
            "cancel_requested": request.cancel_requested,
        }
        if request.target is not None:
            kwargs["target"] = request.target
        return self.runner.run(request.repository, request.action, **kwargs)


def execution_stack(database: LocalDatabase, journal: Journal, runner: object):
    execution = ExecutionCoordinator.for_database(database)
    adapter = RunnerAdapterStub(runner)
    adapters = FixedCapabilityAdapterResolver(adapter)
    executor = CapabilityExecutor(journal, execution, adapters)
    return execution, executor



class FixedCapabilityAdapterResolver:
    def __init__(self, adapter):
        self._adapter = adapter

    def resolve(self, _capability):
        return self._adapter

def fleet_stack(state: LocalState, runner: object):
    repositories = RepositoryService(state, DiscoveryService())
    execution, executor = execution_stack(state.database, state.journal, runner)
    fleet = FleetService(repositories, state, MigrationService(state))
    manager = FleetRunManager(fleet, executor, state.journal, execution)
    return fleet, manager, executor, execution
