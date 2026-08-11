from __future__ import annotations

from tests.factories.runtime_safety import proven_runtime_safety

from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.direct_attempts import DirectOperationAttemptStore
from uv_fleet.runtime.execution import ExecutionCoordinator
from uv_fleet.runtime.journal import Journal
from uv_fleet.runtime.state import LocalState
from uv_fleet.services.capability_executor import CapabilityExecutor
from uv_fleet.services.discovery import DiscoveryService
from uv_fleet.services.fleet import FleetService
from uv_fleet.services.fleet_admission import FleetAdmissionPlanner
from uv_fleet.services.invariant_auditor import SystemInvariantAuditor
from uv_fleet.runtime.workflow_executions import WorkflowExecutionStore
from uv_fleet.runtime.safety import RuntimeSafetyGate
from uv_fleet.services.runtime_safety import RuntimeSafetyService
from uv_fleet.services.migration import MigrationService
from uv_fleet.services.repositories import RepositoryService
from uv_fleet.services.run_manager import FleetRunManager

from tests.fakes.capability_adapters import FixedCapabilityAdapterResolver, RunnerAdapterStub


def execution_stack(database: LocalDatabase, journal: Journal, runner: object):
    execution = ExecutionCoordinator.for_database(database)
    adapter = RunnerAdapterStub(runner)
    adapters = FixedCapabilityAdapterResolver(adapter)
    executor = CapabilityExecutor(
        journal,
        execution,
        adapters,
        direct_attempts=DirectOperationAttemptStore(database),
        runtime_safety=proven_runtime_safety(database),
    )
    return execution, executor


def fleet_stack(state: LocalState, runner: object):
    repositories = RepositoryService(state, DiscoveryService())
    execution, executor = execution_stack(state.database, state.journal, runner)
    fleet = FleetService(repositories, state, MigrationService(state))
    attempts = DirectOperationAttemptStore(state.database)
    workflows = WorkflowExecutionStore(state.database)
    auditor = SystemInvariantAuditor(state.database, state.journal, execution, attempts, workflows)
    safety = RuntimeSafetyService(auditor, RuntimeSafetyGate())
    safety.refresh()
    admission = FleetAdmissionPlanner(state, fleet, auditor, safety)
    manager = FleetRunManager(admission, executor, state.journal, execution)
    return fleet, manager, executor, execution
