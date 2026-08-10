from __future__ import annotations

import inspect

from architecture.common import PYTHON_ROOT, Violation


def check_journal_contract() -> list[Violation]:
    from uv_fleet.core.models.run import FleetRunEvent, FleetRunState
    from uv_fleet.runtime.journal import Journal

    violations: list[Violation] = []
    journal_path = PYTHON_ROOT / "runtime" / "journal.py"
    operation_service_path = PYTHON_ROOT / "services" / "operations.py"
    dependencies_path = PYTHON_ROOT / "api" / "dependencies.py"
    fleet_route_path = PYTHON_ROOT / "api" / "routes" / "fleet.py"
    journal_text = journal_path.read_text(encoding="utf-8")
    view_path = PYTHON_ROOT / "runtime" / "journal_view.py"
    view_text = view_path.read_text(encoding="utf-8")

    for legacy in (
        PYTHON_ROOT / "runtime" / "operation_ledger.py",
        PYTHON_ROOT / "runtime" / "run_log.py",
        PYTHON_ROOT / "runtime" / "results.py",
        PYTHON_ROOT / "runtime" / "locations.py",
    ):
        if legacy.exists():
            violations.append(Violation(legacy, "SQLite local state forbids legacy parallel runtime stores"))

    for required in (
        "class Journal",
        "self._database.transaction(write=True)",
        "def read_view(",
        "def commit_operation(",
        "project_fleet_run([*run_events, candidate], resolver)",
        'self._append(connection, "FLEET_OPERATION", report=canonical, event=candidate)',
        "INSERT INTO journal_entries",
    ):
        if required not in journal_text:
            violations.append(Violation(journal_path, f"durable journal SSOT is missing {required!r}"))

    for required in (
        "class JournalReadView",
        "revision: int",
        "session_id: str",
        "entry.session_id != self.session_id",
        "result_freshness(action, later_actions)",
        "def latest_run_details(",
        "completed_operation_ids(run_events)",
    ):
        if required not in view_text:
            violations.append(Violation(view_path, f"immutable journal read view is missing {required!r}"))
    for forbidden in ("append(", "commit_operation", "sqlite3", "_lock"):
        if forbidden in view_text:
            violations.append(Violation(view_path, f"journal read view must remain projection-only; forbids {forbidden!r}"))

    for forbidden in (
        "self._entries",
        "self._records_by_operation",
        "self._timeline_by_repository",
        "self._event_streams",
        "def repository_completed(",
        "def record(",
        "def set(",
        "def clear(",
        "RLock",
    ):
        if forbidden in journal_text:
            violations.append(Violation(journal_path, f"SQLite journal forbids shadow in-memory state: {forbidden!r}"))

    parameters = inspect.signature(Journal.commit_operation).parameters
    if tuple(parameters) != ("self", "report"):
        violations.append(Violation(journal_path, "commit_operation() must accept one canonical OperationReport"))

    operation_text = operation_service_path.read_text(encoding="utf-8")
    if "self._journal.commit_operation(execution.report)" not in operation_text:
        violations.append(Violation(operation_service_path, "OperationService must commit every report through Journal"))

    dependencies_text = dependencies_path.read_text(encoding="utf-8")
    for required in (
        "def local_database() -> LocalDatabase:",
        "def local_state() -> LocalState:",
        "def journal() -> Journal:",
        "return local_state().journal",
    ):
        if required not in dependencies_text:
            violations.append(Violation(dependencies_path, f"shared SQLite dependency graph is missing {required!r}"))
    for forbidden in ("def session_journal(", "def operation_ledger(", "def run_event_log("):
        if forbidden in dependencies_text:
            violations.append(Violation(dependencies_path, f"parallel/legacy runtime dependency must not return: {forbidden}"))

    copied_outcome_fields = {"policy_id", "verdict", "phase", "reason_code", "risk"}
    restored_event_fields = copied_outcome_fields & set(FleetRunEvent.model_fields)
    if restored_event_fields:
        violations.append(
            Violation(
                PYTHON_ROOT / "core" / "models" / "run.py",
                f"run events must reference committed operations instead of copying outcomes: {sorted(restored_event_fields)}",
            )
        )
    if "policy_ids" in FleetRunState.model_fields:
        violations.append(Violation(PYTHON_ROOT / "core" / "models" / "run.py", "run state must not copy policy provenance"))

    route_text = fleet_route_path.read_text(encoding="utf-8")
    if '@router.post("/run"' in route_text or "deprecated=True" in route_text:
        violations.append(Violation(fleet_route_path, "synchronous compatibility fleet-run API must not return"))
    return violations
