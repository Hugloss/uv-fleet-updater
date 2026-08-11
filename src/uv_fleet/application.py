from __future__ import annotations

from dataclasses import dataclass

from uv_fleet.core.errors import RuntimeQuiescing
from uv_fleet.core.models.runtime_safety import RuntimeSafetyProof
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.direct_attempts import DirectOperationAttemptStore
from uv_fleet.runtime.execution import ExecutionCoordinator, RunExecutionSupervisor
from uv_fleet.runtime.lifecycle import RuntimeLifecycle, RuntimeLifecycleState
from uv_fleet.runtime.safety import RuntimeSafetyGate
from uv_fleet.runtime.state import LocalState
from uv_fleet.runtime.workflow_definitions import WorkflowDefinitionStore
from uv_fleet.runtime.workflow_executions import WorkflowExecutionStore
from uv_fleet.runtime.workflow_scheduler import WorkflowScheduler
from uv_fleet.services.campaigns import CampaignService
from uv_fleet.services.capability_executor import CapabilityExecutor
from uv_fleet.services.command_center import CommandCenterService
from uv_fleet.services.dependencies import DependencyCampaignService
from uv_fleet.services.direct_attempt_recovery import DirectOperationAttemptRecovery
from uv_fleet.services.discovery import DiscoveryService
from uv_fleet.services.filesystem import FilesystemService
from uv_fleet.services.fleet import FleetService
from uv_fleet.services.invariant_auditor import SystemInvariantAuditor
from uv_fleet.services.locations import LocationService
from uv_fleet.services.migration import MigrationService
from uv_fleet.services.recovery import RecoveryService
from uv_fleet.services.repositories import RepositoryService
from uv_fleet.services.run_manager import FleetRunManager
from uv_fleet.services.run_recovery import FleetRunRecovery
from uv_fleet.services.runtime_safety import RuntimeSafetyService
from uv_fleet.services.security import SecurityService
from uv_fleet.services.system_health import SystemHealthService
from uv_fleet.services.workflow_execution import WorkflowExecutionEngine
from uv_fleet.services.workflows import WorkflowService


@dataclass(slots=True)
class ApplicationRuntime:
    """Explicit composition root shared by every process entrypoint."""

    database: LocalDatabase
    state: LocalState
    execution: ExecutionCoordinator
    lifecycle: RuntimeLifecycle
    runtime_safety: RuntimeSafetyService
    direct_attempts: DirectOperationAttemptStore
    supervisor: RunExecutionSupervisor
    capability_executor: CapabilityExecutor
    filesystem: FilesystemService
    locations: LocationService
    discovery: DiscoveryService
    repositories: RepositoryService
    campaigns: CampaignService
    dependency_campaigns: DependencyCampaignService
    migration: MigrationService
    command_center: CommandCenterService
    security: SecurityService
    fleet: FleetService
    runs: FleetRunManager
    system_health: SystemHealthService
    workflow_definitions: WorkflowDefinitionStore
    workflow_executions: WorkflowExecutionStore
    workflows: WorkflowService
    workflow_scheduler: WorkflowScheduler
    recovery: RecoveryService

    @classmethod
    def build(cls) -> "ApplicationRuntime":
        database = LocalDatabase()
        state = LocalState(database)
        execution = ExecutionCoordinator.for_database(database)
        lifecycle = RuntimeLifecycle()
        direct_attempts = DirectOperationAttemptStore(database)
        workflow_definitions = WorkflowDefinitionStore(database)
        workflow_executions = WorkflowExecutionStore(database)
        direct_recovery, auditor, runtime_safety = _prove_startup_safety(
            state, execution, direct_attempts, workflow_executions
        )
        supervisor = RunExecutionSupervisor()
        capability_executor = CapabilityExecutor(
            state.journal,
            execution,
            direct_attempts=direct_attempts,
            runtime_safety=runtime_safety,
        )
        filesystem = FilesystemService()
        locations = LocationService(state)
        discovery = DiscoveryService()
        repositories = RepositoryService(state, discovery)
        campaigns = CampaignService(repositories, state)
        dependency_campaigns = DependencyCampaignService(repositories, state)
        migration = MigrationService(state)
        command_center = CommandCenterService(repositories, state)
        security = SecurityService(repositories, state)
        fleet = FleetService(repositories, state, migration)
        runs = FleetRunManager(
            fleet,
            capability_executor,
            state.journal,
            execution,
            runtime_safety,
            supervisor,
        )
        workflow_engine = WorkflowExecutionEngine(workflow_definitions, workflow_executions, runs)
        workflows = WorkflowService(workflow_definitions, workflow_executions, workflow_engine, runtime_safety)
        workflow_scheduler = WorkflowScheduler(workflows.tick)
        recovery = RecoveryService(direct_attempts, direct_recovery, auditor, runtime_safety)
        return cls(
            database=database,
            state=state,
            execution=execution,
            lifecycle=lifecycle,
            runtime_safety=runtime_safety,
            direct_attempts=direct_attempts,
            supervisor=supervisor,
            capability_executor=capability_executor,
            filesystem=filesystem,
            locations=locations,
            discovery=discovery,
            repositories=repositories,
            campaigns=campaigns,
            dependency_campaigns=dependency_campaigns,
            migration=migration,
            command_center=command_center,
            security=security,
            fleet=fleet,
            runs=runs,
            system_health=SystemHealthService(
                runtime_safety,
                lambda: ([failure] if (failure := workflow_scheduler.snapshot().last_failure) is not None else []),
            ),
            workflow_definitions=workflow_definitions,
            workflow_executions=workflow_executions,
            workflows=workflows,
            workflow_scheduler=workflow_scheduler,
            recovery=recovery,
        )

    def refresh_safety(self) -> RuntimeSafetyProof:
        return self.runtime_safety.refresh()

    def start_background(self) -> None:
        state = self.lifecycle.mark_running()
        if state is not RuntimeLifecycleState.RUNNING:
            raise RuntimeQuiescing(f"Runtime cannot restart background work from {state.value}")
        if self.runtime_safety.proof().effects_allowed:
            self.workflow_scheduler.start()

    def shutdown(self, *, wait_for_runs: bool = False) -> None:
        if not self.lifecycle.begin_quiesce():
            return
        self.workflow_scheduler.stop()
        self.runs.quiesce()
        if not wait_for_runs:
            self.runs.cancel_active_for_shutdown()
        self.runs.shutdown(wait=True)
        self.lifecycle.close()

def _prove_startup_safety(
    state: LocalState,
    execution: ExecutionCoordinator,
    direct_attempts: DirectOperationAttemptStore,
    workflow_executions: WorkflowExecutionStore,
) -> tuple[DirectOperationAttemptRecovery, SystemInvariantAuditor, RuntimeSafetyService]:
    """Reconcile crash state and record the first fail-closed invariant proof."""
    FleetRunRecovery(state.journal, execution).recover()
    direct_recovery = DirectOperationAttemptRecovery(direct_attempts, state.journal)
    direct_recovery.recover()
    auditor = SystemInvariantAuditor(state.database, state.journal, execution, direct_attempts, workflow_executions)
    gate = RuntimeSafetyGate()
    service = RuntimeSafetyService(auditor, gate)
    service.refresh()
    return direct_recovery, auditor, service

