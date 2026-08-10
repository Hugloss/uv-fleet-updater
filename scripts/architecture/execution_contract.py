from __future__ import annotations

from architecture.common import PYTHON_ROOT, Violation


def check_execution_contract() -> list[Violation]:
    violations: list[Violation] = []
    database_path = PYTHON_ROOT / "runtime" / "database.py"
    execution_path = PYTHON_ROOT / "runtime" / "execution.py"
    coordinator_path = PYTHON_ROOT / "runtime" / "coordinator.py"
    operation_path = PYTHON_ROOT / "services" / "operations.py"
    manager_path = PYTHON_ROOT / "services" / "run_manager.py"
    command_path = PYTHON_ROOT / "integrations" / "commands.py"
    route_path = PYTHON_ROOT / "api" / "routes" / "fleet.py"

    database_text = database_path.read_text(encoding="utf-8")
    execution_text = execution_path.read_text(encoding="utf-8")
    coordinator_text = coordinator_path.read_text(encoding="utf-8")
    operation_text = operation_path.read_text(encoding="utf-8")
    manager_text = manager_path.read_text(encoding="utf-8")
    command_text = command_path.read_text(encoding="utf-8")
    route_text = route_path.read_text(encoding="utf-8")

    for required in (
        "CREATE TABLE IF NOT EXISTS execution_lease",
        "lease_token TEXT NOT NULL UNIQUE",
        "heartbeat_at TEXT NOT NULL",
        "cancel_requested_at TEXT",
    ):
        if required not in database_text:
            violations.append(Violation(database_path, f"SQLite execution lease missing {required!r}"))

    for required in (
        "class ExecutionLeaseManager",
        "def acquire_direct(",
        "def acquire_fleet(",
        "def heartbeat(",
        "def request_cancel(",
        "def cancellation_requested(",
        "def release(",
        "revisioned=False",
        "LEASE_TIMEOUT",
    ):
        if required not in execution_text:
            violations.append(Violation(execution_path, f"execution admission contract missing {required!r}"))

    for forbidden in ("class RepositoryOperationLocks", "_active_run_id", "active_execution ="):
        for path, text in ((execution_path, execution_text), (operation_path, operation_text), (manager_path, manager_text)):
            if forbidden in text:
                violations.append(Violation(path, f"parallel execution truth must not return: {forbidden!r}"))

    if (PYTHON_ROOT / "runtime" / "operation_locks.py").exists():
        violations.append(
            Violation(
                PYTHON_ROOT / "runtime" / "operation_locks.py",
                "process-local operation locks must not coexist with the SQLite execution lease",
            )
        )

    for required in (
        "class ExecutionCoordinator",
        "class ExecutionSession",
        "def reserve_direct(",
        "def reserve_fleet(",
        "def activate(",
        "def request_cancel(",
    ):
        if required not in coordinator_text:
            violations.append(Violation(coordinator_path, f"execution coordinator contract missing {required!r}"))

    for required in (
        "self._execution.reserve_direct()",
        "fleet_execution.assert_fleet_owner(fleet_run_id)",
        "execution.assert_owner()",
    ):
        if required not in operation_text:
            violations.append(Violation(operation_path, f"operation execution must use the coordinator session: {required!r}"))

    for required in (
        "self._execution.reserve_fleet(fleet_run_id)",
        "self._journal.request_cancel(fleet_run_id)",
        "self._journal.cancel_run(fleet_run_id)",
        "self._execution.request_cancel(fleet_run_id)",
    ):
        if required not in manager_text:
            violations.append(Violation(manager_path, f"fleet execution/cancellation contract missing {required!r}"))

    for required in ("subprocess.Popen(", "start_new_session=", "_terminate_process_group(process)"):
        if required not in command_text:
            violations.append(Violation(command_path, f"cancellable subprocess contract missing {required!r}"))

    if '@router.post("/runs/{fleet_run_id}/cancel"' not in route_text:
        violations.append(Violation(route_path, "fleet cancellation must be exposed through the canonical run API"))
    return violations
