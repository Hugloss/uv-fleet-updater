from __future__ import annotations

import inspect

from architecture.common import PYTHON_ROOT, Violation


def check_journal_contract() -> list[Violation]:
    from uv_fleet.core.models.run import FleetRunEvent, FleetRunState
    from uv_fleet.runtime.journal import Journal

    violations: list[Violation] = []
    journal_path = PYTHON_ROOT / "runtime" / "journal.py"
    executor_path = PYTHON_ROOT / "services" / "capability_executor.py"
    dependencies_path = PYTHON_ROOT / "api" / "dependencies.py"
    fleet_route_path = PYTHON_ROOT / "api" / "routes" / "fleet_runs.py"
    journal_text = journal_path.read_text(encoding="utf-8")
    store_path = PYTHON_ROOT / "runtime" / "journal_store.py"
    store_text = store_path.read_text(encoding="utf-8")
    view_path = PYTHON_ROOT / "runtime" / "journal_view.py"
    view_text = view_path.read_text(encoding="utf-8")
    index_path = PYTHON_ROOT / "runtime" / "journal_index.py"
    index_text = index_path.read_text(encoding="utf-8")
    cache_path = PYTHON_ROOT / "runtime" / "journal_cache.py"
    cache_text = cache_path.read_text(encoding="utf-8")

    for required in (
        "class Journal",
        "self._database.transaction(write=True)",
        "def read_view(",
        "def read_view_from_connection(",
        "def commit_operation(",
        "project_fleet_run([*run_events, candidate], resolver)",
    ):
        if required not in journal_text:
            violations.append(Violation(journal_path, f"durable journal SSOT is missing {required!r}"))

    for required in (
        "class JournalFactStore",
        "JournalFactCodec.encode(report=report, event=event)",
        "previous_hash",
        "fact_hash",
        "INSERT INTO journal_entries",
        "self._read_cache.invalidate()",
        "JournalReadView.from_entries",
    ):
        if required not in store_text:
            violations.append(Violation(store_path, f"Journal fact-store integrity owner is missing {required!r}"))

    for required in (
        "class JournalReadView",
        "revision: int",
        "session_id: str",
        "def from_entries(",
        "JournalIndex.build(entries)",
    ):
        if required not in view_text:
            violations.append(Violation(view_path, f"immutable indexed JournalReadView is missing {required!r}"))
    for required in (
        "class JournalIndex",
        "entry.session_id != session_id",
        "result_freshness(action, later_actions)",
        "completed_operation_ids(list(run_events))",
        "for entry in reversed(timeline)",
    ):
        if required not in index_text:
            violations.append(Violation(index_path, f"private Journal read index is missing {required!r}"))
    for forbidden in ("sqlite3", "INSERT ", "UPDATE ", "DELETE ", "transaction(write=True"):
        if forbidden in view_text:
            violations.append(Violation(view_path, "JournalReadView must remain derived memory without durable authority"))

    for required in (
        "class JournalReadCache",
        "JournalFileSignature",
        "revision",
        "fact_hash",
        "wal_mtime_ns",
        "def invalidate(",
    ):
        if required not in cache_text:
            violations.append(Violation(cache_path, f"revision-aware verified read cache is missing {required!r}"))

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

    if tuple(inspect.signature(Journal.commit_operation).parameters) != ("self", "report"):
        violations.append(Violation(journal_path, "commit_operation() must accept one canonical OperationReport"))

    executor_text = executor_path.read_text(encoding="utf-8")
    if "ExecutionCommitBoundary" not in executor_text or "self._commit.commit(session, result.report)" not in executor_text:
        violations.append(Violation(executor_path, "CapabilityExecutor must commit through the guarded execution boundary"))

    dependencies_text = dependencies_path.read_text(encoding="utf-8")
    application_path = PYTHON_ROOT / "application.py"
    application_text = application_path.read_text(encoding="utf-8")
    for required in (
        "class ApplicationRuntime",
        "database = LocalDatabase()",
        "mutation_guard=DurableScopeMutationGuard(execution, journal)",
        "capability_executor = CapabilityExecutor(",
    ):
        if required not in application_text:
            violations.append(Violation(application_path, f"shared SQLite composition root is missing {required!r}"))
    if "return ApplicationRuntime.build()" not in dependencies_text:
        violations.append(Violation(dependencies_path, "API dependencies must resolve the shared SQLite graph through ApplicationRuntime"))
    copied_outcome_fields = {"policy_id", "verdict", "phase", "reason_code", "risk"}
    restored_event_fields = copied_outcome_fields & set(FleetRunEvent.model_fields)
    if restored_event_fields:
        violations.append(Violation(PYTHON_ROOT / "core" / "models" / "run.py", f"run events must reference committed operations instead of copying outcomes: {sorted(restored_event_fields)}"))
    if "policy_ids" in FleetRunState.model_fields:
        violations.append(Violation(PYTHON_ROOT / "core" / "models" / "run.py", "run state must not copy policy provenance"))

    route_text = fleet_route_path.read_text(encoding="utf-8")
    if '@router.post("/run"' in route_text:
        violations.append(Violation(fleet_route_path, "alternate synchronous fleet-run writer route is forbidden"))
    return violations
