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
from uv_fleet.runtime.journal import Journal
from uv_fleet.runtime.scope_mutation_guard import DurableScopeMutationGuard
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
from uv_fleet.services.fleet_admission import FleetAdmissionPlanner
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
class _RuntimeFoundation:
    database: LocalDatabase
    state: LocalState
    execution: ExecutionCoordinator
    lifecycle: RuntimeLifecycle
    direct_attempts: DirectOperationAttemptStore
    workflow_definitions: WorkflowDefinitionStore
    workflow_executions: WorkflowExecutionStore
    direct_recovery: DirectOperationAttemptRecovery
    auditor: SystemInvariantAuditor
    runtime_safety: RuntimeSafetyService
    supervisor: RunExecutionSupervisor
    capability_executor: CapabilityExecutor


@dataclass(slots=True)
class _ProductServices:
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
    workflows: WorkflowService
    workflow_scheduler: WorkflowScheduler
    recovery: RecoveryService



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
        foundation = _build_runtime_foundation()
        product = _build_product_services(foundation)
        return cls(
            database=foundation.database,
            state=foundation.state,
            execution=foundation.execution,
            lifecycle=foundation.lifecycle,
            runtime_safety=foundation.runtime_safety,
            direct_attempts=foundation.direct_attempts,
            supervisor=foundation.supervisor,
            capability_executor=foundation.capability_executor,
            filesystem=product.filesystem,
            locations=product.locations,
            discovery=product.discovery,
            repositories=product.repositories,
            campaigns=product.campaigns,
            dependency_campaigns=product.dependency_campaigns,
            migration=product.migration,
            command_center=product.command_center,
            security=product.security,
            fleet=product.fleet,
            runs=product.runs,
            system_health=SystemHealthService(
                foundation.runtime_safety,
                lambda: ([failure] if (failure := product.workflow_scheduler.snapshot().last_failure) is not None else []),
            ),
            workflow_definitions=foundation.workflow_definitions,
            workflow_executions=foundation.workflow_executions,
            workflows=product.workflows,
            workflow_scheduler=product.workflow_scheduler,
            recovery=product.recovery,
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


def _build_runtime_foundation() -> _RuntimeFoundation:
    """Compose persistence, execution and startup safety with statically visible dependencies."""
    database = LocalDatabase()
    journal = Journal(database)
    execution = ExecutionCoordinator.for_database(database)
    state = LocalState(
        database,
        journal=journal,
        mutation_guard=DurableScopeMutationGuard(execution, journal),
    )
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
    return _RuntimeFoundation(
        database=database,
        state=state,
        execution=execution,
        lifecycle=lifecycle,
        direct_attempts=direct_attempts,
        workflow_definitions=workflow_definitions,
        workflow_executions=workflow_executions,
        direct_recovery=direct_recovery,
        auditor=auditor,
        runtime_safety=runtime_safety,
        supervisor=supervisor,
        capability_executor=capability_executor,
    )


def _build_product_services(foundation: _RuntimeFoundation) -> _ProductServices:
    """Compose domain/product services without a registry or service-locator lookup."""
    filesystem = FilesystemService()
    locations = LocationService(foundation.state)
    discovery = DiscoveryService()
    repositories = RepositoryService(foundation.state, discovery)
    campaigns = CampaignService(repositories, foundation.state)
    dependency_campaigns = DependencyCampaignService(repositories, foundation.state)
    migration = MigrationService(foundation.state)
    command_center = CommandCenterService(repositories, foundation.state)
    security = SecurityService(repositories, foundation.state)
    fleet = FleetService(repositories, foundation.state, migration)
    fleet_admission = FleetAdmissionPlanner(
        foundation.state,
        fleet,
        foundation.auditor,
        foundation.runtime_safety,
    )
    runs = FleetRunManager(
        fleet_admission,
        foundation.capability_executor,
        foundation.state.journal,
        foundation.execution,
        foundation.supervisor,
    )
    workflow_engine = WorkflowExecutionEngine(
        foundation.workflow_definitions, foundation.workflow_executions, runs
    )
    workflows = WorkflowService(
        foundation.workflow_definitions,
        foundation.workflow_executions,
        workflow_engine,
        foundation.runtime_safety,
    )
    workflow_scheduler = WorkflowScheduler(workflows.tick)
    recovery = RecoveryService(
        foundation.direct_attempts,
        foundation.direct_recovery,
        foundation.auditor,
        foundation.runtime_safety,
    )
    return _ProductServices(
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
        workflows=workflows,
        workflow_scheduler=workflow_scheduler,
        recovery=recovery,
    )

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

