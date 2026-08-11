from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.factories.runtime_safety import proven_runtime_safety
from uv_fleet.application import ApplicationRuntime
from uv_fleet.core.errors import ErrorKind, RuntimeSafetyBlocked, StateConflict
from uv_fleet.core.models.recovery import InvariantAudit, InvariantFinding, InvariantSeverity
from uv_fleet.core.models.runtime_safety import RuntimeSafetyProof
from uv_fleet.core.models.tool_health import ToolHealth
from uv_fleet.core.vocabulary import OperationAction, RuntimeSafetyStatus, SystemHealthStatus
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.direct_attempts import DirectOperationAttemptStore
from uv_fleet.runtime.execution import ExecutionCoordinator
from uv_fleet.runtime.journal import Journal
from uv_fleet.runtime.lifecycle import RuntimeLifecycle
from uv_fleet.runtime.safety import RuntimeSafetyGate
from uv_fleet.runtime.workflow_scheduler import WorkflowScheduler
from uv_fleet.services.capability_executor import CapabilityExecutor
from uv_fleet.services.run_manager import FleetRunManager
from uv_fleet.services.runtime_safety import RuntimeSafetyService
from uv_fleet.services.system_health import SystemHealthService
from uv_fleet.services.workflows import WorkflowService
from tests.fakes.capability_adapters import FixedCapabilityAdapterResolver


class _NeverAdapter:
    def __init__(self) -> None:
        self.calls = 0

    def execute(self, _request):
        self.calls += 1
        raise AssertionError("adapter must not run while safety proof is degraded")


class _BlockedAdmission:
    def __init__(self, runtime_safety: RuntimeSafetyService) -> None:
        self._runtime_safety = runtime_safety

    def plan(self, *_args, **_kwargs):
        self._runtime_safety.admit_effects()
        raise AssertionError("admission planning must not continue while safety proof is degraded")


class _UnusedExecutor:
    pass


def _degraded_service(database: LocalDatabase | None = None) -> RuntimeSafetyService:
    revision = database.durable_revision() if database is not None else 0

    class Auditor:
        def current_durable_revision(self) -> int:
            return database.durable_revision() if database is not None else revision

        def audit(self) -> InvariantAudit:
            return InvariantAudit(
                durable_revision=self.current_durable_revision(),
                findings=[InvariantFinding(
                    code="BROKEN_INVARIANT",
                    severity=InvariantSeverity.ERROR,
                    message="unsafe durable state",
                )],
            )

    gate = RuntimeSafetyGate()
    service = RuntimeSafetyService(Auditor(), gate)  # type: ignore[arg-type]
    service.refresh()
    return service


def test_runtime_safety_gate_fails_closed_before_proof() -> None:
    gate = RuntimeSafetyGate()
    assert gate.proof().status is RuntimeSafetyStatus.UNPROVEN
    with pytest.raises(RuntimeSafetyBlocked, match="UNPROVEN"):
        gate.require_effects_allowed()


def test_runtime_safety_gate_allows_only_healthy_proof() -> None:
    gate = RuntimeSafetyGate()
    gate.record(InvariantAudit(durable_revision=0, findings=[InvariantFinding(
        code="BROKEN_INVARIANT", severity=InvariantSeverity.ERROR, message="unsafe durable state"
    )]))
    with pytest.raises(RuntimeSafetyBlocked, match="BROKEN_INVARIANT"):
        gate.require_effects_allowed()
    gate.record(InvariantAudit(durable_revision=0))
    gate.require_effects_allowed()
    assert gate.proof().status is RuntimeSafetyStatus.PROVEN_SAFE


def test_direct_effect_is_blocked_before_attempt_or_adapter(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    journal = Journal(database)
    attempts = DirectOperationAttemptStore(database)
    adapter = _NeverAdapter()
    executor = CapabilityExecutor(
        journal,
        ExecutionCoordinator.for_database(database),
        FixedCapabilityAdapterResolver(adapter),
        direct_attempts=attempts,
        runtime_safety=_degraded_service(database),
    )

    with pytest.raises(RuntimeSafetyBlocked):
        executor.run_direct(tmp_path / "repo", OperationAction.UPDATE)

    assert adapter.calls == 0
    assert attempts.all() == []


def test_fleet_run_is_blocked_before_lease_or_journal_admission(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    journal = Journal(database)
    execution = ExecutionCoordinator.for_database(database)
    manager = FleetRunManager(
        _BlockedAdmission(_degraded_service(database)),  # type: ignore[arg-type]
        _UnusedExecutor(),  # type: ignore[arg-type]
        journal,
        execution,
    )

    with pytest.raises(RuntimeSafetyBlocked):
        manager.start(OperationAction.UPDATE, fleet_run_id="fleet-blocked")

    assert journal.read_view().run_detail("fleet-blocked") is None
    assert execution.active_lease() is None
    manager.shutdown(wait=True)


def test_workflow_start_is_blocked_before_engine_admission() -> None:
    class Engine:
        calls = 0

        def start(self, _workflow_id: str):
            self.calls += 1
            raise AssertionError("workflow engine must not run while degraded")

    engine = Engine()
    service = WorkflowService(
        SimpleNamespace(),  # type: ignore[arg-type]
        SimpleNamespace(),  # type: ignore[arg-type]
        engine,  # type: ignore[arg-type]
        _degraded_service(),
    )
    with pytest.raises(RuntimeSafetyBlocked):
        service.start("workflow-1")
    assert engine.calls == 0


def test_degraded_runtime_does_not_start_background_scheduler() -> None:
    class Scheduler:
        starts = 0

        def start(self) -> None:
            self.starts += 1

    runtime = object.__new__(ApplicationRuntime)
    runtime.lifecycle = RuntimeLifecycle()
    runtime.runtime_safety = SimpleNamespace(
        proof=lambda: RuntimeSafetyProof(
            status=RuntimeSafetyStatus.DEGRADED,
            findings=[InvariantFinding(
                code="JOURNAL_INTEGRITY_FAILED",
                severity=InvariantSeverity.ERROR,
                message="corrupt",
            )],
        )
    )
    scheduler = Scheduler()
    runtime.workflow_scheduler = scheduler

    runtime.start_background()

    assert scheduler.starts == 0


def test_runtime_safety_service_refreshes_shared_gate() -> None:
    audits = [
        InvariantAudit(durable_revision=0, findings=[InvariantFinding(
            code="STALE_LEASE",
            severity=InvariantSeverity.ERROR,
            message="unsafe",
        )]),
        InvariantAudit(durable_revision=0),
    ]

    class Auditor:
        def current_durable_revision(self) -> int:
            return audits[0].durable_revision if audits else 0

        def audit(self) -> InvariantAudit:
            return audits.pop(0)

    gate = RuntimeSafetyGate()
    service = RuntimeSafetyService(Auditor(), gate)  # type: ignore[arg-type]
    assert service.refresh().status is RuntimeSafetyStatus.DEGRADED
    with pytest.raises(RuntimeSafetyBlocked):
        gate.require_effects_allowed()
    assert service.refresh().status is RuntimeSafetyStatus.PROVEN_SAFE
    gate.require_effects_allowed()


def test_scheduler_preserves_typed_domain_failure() -> None:
    class BackgroundConflict(StateConflict):
        code = "BACKGROUND_CONFLICT"
        retryable = True

    def tick(_startup_seen: set[str]) -> None:
        raise BackgroundConflict("scheduler conflict")

    scheduler = WorkflowScheduler(tick, interval_seconds=60)
    scheduler.tick()
    snapshot = scheduler.snapshot()

    assert snapshot.failures == 1
    assert snapshot.last_failure is not None
    assert snapshot.last_failure.code == "BACKGROUND_CONFLICT"
    assert snapshot.last_failure.kind is ErrorKind.CONFLICT
    assert snapshot.last_failure.retryable


def test_system_health_reports_degraded_runtime_safety(monkeypatch: pytest.MonkeyPatch) -> None:
    proof = RuntimeSafetyProof(
        status=RuntimeSafetyStatus.DEGRADED,
        findings=[InvariantFinding(
            code="JOURNAL_INTEGRITY_FAILED",
            severity=InvariantSeverity.ERROR,
            message="corrupt",
        )],
    )
    service = SystemHealthService(SimpleNamespace(refresh=lambda: proof), lambda: [])  # type: ignore[arg-type]
    # Avoid coupling this assertion to host-installed tool versions; the runtime proof alone drives DEGRADED.
    from uv_fleet.core.vocabulary import ToolStatus
    monkeypatch.setattr(service, "_inspect_tool", lambda name, required: ToolHealth(name=name, required=required, status=ToolStatus.READY))
    health = service.inspect()
    assert health.status is SystemHealthStatus.DEGRADED
    assert not health.runtime_safety.effects_allowed
