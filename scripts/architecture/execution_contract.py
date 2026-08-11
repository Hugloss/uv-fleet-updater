from __future__ import annotations

from architecture.common import PYTHON_ROOT, Violation


def check_execution_contract() -> list[Violation]:
    violations: list[Violation] = []
    database_path = PYTHON_ROOT / "runtime" / "database.py"
    coordinator_path = PYTHON_ROOT / "runtime" / "execution" / "coordinator.py"
    lease_path = PYTHON_ROOT / "runtime" / "execution" / "sqlite_lease.py"
    executor_path = PYTHON_ROOT / "services" / "capability_executor.py"
    manager_path = PYTHON_ROOT / "services" / "run_manager.py"
    command_path = PYTHON_ROOT / "engine" / "command.py"
    route_path = PYTHON_ROOT / "api" / "routes" / "fleet.py"

    database_text = database_path.read_text(encoding="utf-8")
    coordinator_text = coordinator_path.read_text(encoding="utf-8")
    lease_text = lease_path.read_text(encoding="utf-8")
    executor_text = executor_path.read_text(encoding="utf-8")
    manager_text = manager_path.read_text(encoding="utf-8")
    command_text = command_path.read_text(encoding="utf-8")
    route_text = route_path.read_text(encoding="utf-8")

    for required in (
        "CREATE TABLE IF NOT EXISTS execution_lease", "lease_token TEXT NOT NULL UNIQUE",
        "heartbeat_at TEXT NOT NULL", "cancel_requested_at TEXT",
    ):
        if required not in database_text:
            violations.append(Violation(database_path, f"SQLite execution lease missing {required!r}"))

    for required in (
        "class SQLiteExecutionLeaseStore", "def acquire_direct(", "def acquire_fleet_with(", "def heartbeat(",
        "def request_cancel_with(", "def cancellation_requested(", "def release(", "revisioned=False", "LeasePolicy",
    ):
        if required not in lease_text:
            violations.append(Violation(lease_path, f"private SQLite lease contract missing {required!r}"))

    for required in (
        "class ExecutionCoordinator", "class ExecutionSession", "def reserve_direct(", "def reserve_fleet_with(",
        "def activate(", "def request_cancel_with(", "ExecutionLeaseStore", "SQLiteExecutionLeaseStore",
        "ExecutionLeaseHeartbeat", "self._heartbeat.monitor(lease)",
    ):
        if required not in coordinator_text:
            violations.append(Violation(coordinator_path, f"execution coordinator contract missing {required!r}"))

    for path in list((PYTHON_ROOT / "services").rglob("*.py")) + list((PYTHON_ROOT / "api").rglob("*.py")) + list((PYTHON_ROOT / "integrations").rglob("*.py")):
        if "runtime.execution.sqlite_lease" in path.read_text(encoding="utf-8"):
            violations.append(Violation(path, "application layers must not import the private SQLite lease store"))

    for required in (
        "class CapabilityExecutor", "self._execution.reserve_direct(", "session.assert_fleet_owner(fleet_run_id)",
        "ExecutionCommitBoundary", "self._commit.commit(session, result.report)", "capability_for(request.action, request.target)",
    ):
        if required not in executor_text:
            violations.append(Violation(executor_path, f"CapabilityExecutor contract missing {required!r}"))

    adapter_path = PYTHON_ROOT / "core" / "ports" / "capability_adapter.py"
    adapter_text = adapter_path.read_text(encoding="utf-8")
    for required in ("class CapabilityExecutionRequest", "class CapabilityAdapter(Protocol)", "class CapabilityAdapterResolver(Protocol)", "def execute(", "def resolve("):
        if required not in adapter_text:
            violations.append(Violation(adapter_path, f"typed capability adapter port missing {required!r}"))
    if "CapabilityAdapters" in executor_text or "Adapter = Callable" in executor_text:
        violations.append(Violation(executor_path, "loose/test-only capability adapter seams must not return to production"))
    commit_boundary = PYTHON_ROOT / "runtime" / "execution" / "commit_boundary.py"
    commit_text = commit_boundary.read_text(encoding="utf-8")
    adapter_index = executor_text.find("adapter.execute(request)")
    guarded_commit_index = executor_text.find("self._commit.commit(session, result.report)", adapter_index)
    if min(adapter_index, guarded_commit_index) < 0 or not adapter_index < guarded_commit_index:
        violations.append(Violation(executor_path, "adapter result must flow immediately into the guarded commit boundary"))
    owner_index = commit_text.find("owner.assert_owner()")
    journal_commit_index = commit_text.find("self.journal.commit_operation(report)", owner_index)
    if min(owner_index, journal_commit_index) < 0 or not owner_index < journal_commit_index:
        violations.append(Violation(commit_boundary, "guarded commit must re-prove ownership immediately before Journal commit"))
    for path in (PYTHON_ROOT / "services").rglob("*.py"):
        if path != executor_path and ".commit_operation(" in path.read_text(encoding="utf-8"):
            violations.append(Violation(path, "services must not bypass ExecutionCommitBoundary with direct Journal commits"))

    errors_path = PYTHON_ROOT / "core" / "errors.py"
    errors_text = errors_path.read_text(encoding="utf-8")
    for required in (
        "class FleetDomainError", "class InvalidRunTransition", "class RunNotFound",
        "class OperationNotFound", "class CapabilityUnavailable", "class TargetSelectionError",
        "class JournalConflict", "class ExecutionBusy", "class LeaseLost", "class OwnershipLost",
        "class OperationSuperseded", "class OperationCancelled",
    ):
        if required not in errors_text:
            violations.append(Violation(errors_path, f"execution domain error hierarchy missing {required!r}"))

    for required in (
        "self._execution.reserve_fleet_with(",
        "self._journal.admit_run_in(",
        "self._execution.request_cancel_with(",
        "self._journal.request_cancel_in(connection, fleet_run_id)",
        "self._journal.terminalize_run(",
        "self._run_execution.execute(",
    ):
        if required not in manager_text:
            violations.append(Violation(manager_path, f"fleet admission/cancellation contract missing {required!r}"))

    run_execution = PYTHON_ROOT / "services" / "fleet_run_execution.py"
    target_execution = PYTHON_ROOT / "services" / "fleet_target_execution.py"
    run_execution_text = run_execution.read_text(encoding="utf-8")
    target_execution_text = target_execution.read_text(encoding="utf-8")
    for token in ("class FleetRunExecution", "self._execution.activate(ticket)", "self._journal.start_run(", "self._targets.execute(", "self._journal.terminalize_run("):
        if token not in run_execution_text:
            violations.append(Violation(run_execution, f"structured Fleet run execution owner missing {token!r}"))
    for token in ("class FleetTargetExecution", "ThreadPoolExecutor", "self._executor.run_fleet(", "session.cancel_requested()"):
        if token not in target_execution_text:
            violations.append(Violation(target_execution, f"repository-target execution owner missing {token!r}"))
    for forbidden in ("ThreadPoolExecutor", "_execute_targets", "_execute_one", "_terminalize"):
        if forbidden in manager_text:
            violations.append(Violation(manager_path, f"FleetRunManager must remain admission/query/cancel-only; forbids {forbidden!r}"))

    supervisor_path = PYTHON_ROOT / "runtime" / "execution" / "run_supervisor.py"
    supervisor_text = supervisor_path.read_text(encoding="utf-8")
    for required in ("class RunExecutionSupervisor", "ThreadPoolExecutor", "def submit(", "def shutdown("):
        if required not in supervisor_text:
            violations.append(Violation(supervisor_path, f"structured run supervisor missing {required!r}"))
    if "Thread(" in manager_text or "daemon=True" in manager_text:
        violations.append(Violation(manager_path, "FleetRunManager must not own unmanaged daemon threads"))
    if "self._supervisor.submit(" not in manager_text:
        violations.append(Violation(manager_path, "FleetRunManager must submit lifecycle work through RunExecutionSupervisor"))

    for required in ("subprocess.Popen(", "start_new_session=", "_terminate_process_group(process)"):
        if required not in command_text:
            violations.append(Violation(command_path, f"cancellable subprocess contract missing {required!r}"))

    if '@router.post("/runs/{fleet_run_id}/cancel"' not in route_text:
        violations.append(Violation(route_path, "fleet cancellation must be exposed through the canonical run API"))

    return violations
