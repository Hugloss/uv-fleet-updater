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
        "class SQLiteExecutionLeaseStore", "def acquire_direct(", "def acquire_fleet(", "def heartbeat(",
        "def request_cancel(", "def cancellation_requested(", "def release(", "revisioned=False", "LEASE_TIMEOUT",
    ):
        if required not in lease_text:
            violations.append(Violation(lease_path, f"private SQLite lease contract missing {required!r}"))

    for required in (
        "class ExecutionCoordinator", "class ExecutionSession", "def reserve_direct(", "def reserve_fleet(",
        "def activate(", "def request_cancel(", "SQLiteExecutionLeaseStore",
    ):
        if required not in coordinator_text:
            violations.append(Violation(coordinator_path, f"execution coordinator contract missing {required!r}"))

    for path in list((PYTHON_ROOT / "services").rglob("*.py")) + list((PYTHON_ROOT / "api").rglob("*.py")) + list((PYTHON_ROOT / "integrations").rglob("*.py")):
        if "runtime.execution.sqlite_lease" in path.read_text(encoding="utf-8"):
            violations.append(Violation(path, "application layers must not import the private SQLite lease store"))

    for required in (
        "class CapabilityExecutor", "self._execution.reserve_direct()", "session.assert_fleet_owner(fleet_run_id)",
        "session.assert_owner()", "self._journal.commit_operation(result.report)", "capability_for(action, target)",
    ):
        if required not in executor_text:
            violations.append(Violation(executor_path, f"CapabilityExecutor contract missing {required!r}"))

    for required in (
        "self._execution.reserve_fleet(fleet_run_id)", "self._journal.request_cancel(fleet_run_id)",
        "self._journal.cancel_run(fleet_run_id)", "self._execution.request_cancel(fleet_run_id)",
        "self._executor.run_fleet(",
    ):
        if required not in manager_text:
            violations.append(Violation(manager_path, f"fleet lifecycle contract missing {required!r}"))

    for required in ("subprocess.Popen(", "start_new_session=", "_terminate_process_group(process)"):
        if required not in command_text:
            violations.append(Violation(command_path, f"cancellable subprocess contract missing {required!r}"))

    if '@router.post("/runs/{fleet_run_id}/cancel"' not in route_text:
        violations.append(Violation(route_path, "fleet cancellation must be exposed through the canonical run API"))

    for forbidden in (
        PYTHON_ROOT / "runtime" / "operation_locks.py",
        PYTHON_ROOT / "runtime" / "execution.py",
        PYTHON_ROOT / "runtime" / "coordinator.py",
    ):
        if forbidden.exists() and forbidden.is_file():
            violations.append(Violation(forbidden, "obsolete execution architecture must not return"))
    return violations
