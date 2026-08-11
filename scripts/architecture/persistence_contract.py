from __future__ import annotations

from architecture.common import PYTHON_ROOT, Violation


def check_sqlite_persistence_contract() -> list[Violation]:
    violations: list[Violation] = []
    database_path = PYTHON_ROOT / "runtime" / "database.py"
    state_path = PYTHON_ROOT / "runtime" / "state.py"
    journal_path = PYTHON_ROOT / "runtime" / "journal.py"
    journal_store_path = PYTHON_ROOT / "runtime" / "journal_store.py"
    workflow_definition_path = PYTHON_ROOT / "runtime" / "workflow_definitions.py"
    workflow_execution_path = PYTHON_ROOT / "runtime" / "workflow_executions.py"
    direct_attempt_path = PYTHON_ROOT / "runtime" / "direct_attempts.py"
    direct_attempt_records_path = PYTHON_ROOT / "runtime" / "direct_attempt_records.py"
    exclusions_path = PYTHON_ROOT / "runtime" / "exclusions.py"
    durable_revision_path = PYTHON_ROOT / "runtime" / "durable_revision.py"
    lease_path = PYTHON_ROOT / "runtime" / "execution" / "sqlite_lease.py"
    scope_guard_path = PYTHON_ROOT / "runtime" / "scope_mutation_guard.py"
    fleet_path = PYTHON_ROOT / "services" / "fleet.py"

    database_text = database_path.read_text(encoding="utf-8")
    state_text = state_path.read_text(encoding="utf-8")
    journal_text = journal_path.read_text(encoding="utf-8") + journal_store_path.read_text(encoding="utf-8")
    exclusions_text = exclusions_path.read_text(encoding="utf-8")
    durable_revision_text = durable_revision_path.read_text(encoding="utf-8")
    fleet_text = fleet_path.read_text(encoding="utf-8")
    scope_guard_text = scope_guard_path.read_text(encoding="utf-8")

    for required in (
        "class LocalDatabase", 'connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")',
        'connection.execute("PRAGMA journal_mode = WAL")', "CREATE TABLE IF NOT EXISTS locations",
        "CREATE TABLE IF NOT EXISTS journal_entries", "CREATE TABLE IF NOT EXISTS execution_lease",
        "CREATE TABLE IF NOT EXISTS workflow_definitions", "CREATE TABLE IF NOT EXISTS workflow_executions",
        "CREATE TABLE IF NOT EXISTS direct_operation_attempts",
        "advance_durable_revision(connection)", "PRAGMA user_version",
    ):
        if required not in database_text:
            violations.append(Violation(database_path, f"SQLite persistence boundary missing {required!r}"))

    for required in (
        "class LocalStateReadView", "class LocalState", "with self.database.transaction() as connection:",
        "read_durable_revision(connection)", "read_exclusions(connection)",
        "self.journal.read_view_from_connection(connection)", "MappingProxyType", "self._mutation_guard.require_idle(connection)",
    ):
        if required not in state_text:
            violations.append(Violation(state_path, f"transactional state read/write boundary missing {required!r}"))

    for required in ('kind IN (\'OPERATION\', \'RUN_EVENT\', \'FLEET_OPERATION\')', "INSERT INTO journal_entries"):
        if required not in database_text + journal_text:
            violations.append(Violation(journal_path, f"durable append-only journal missing {required!r}"))

    for required in ("class DurableScopeMutationGuard", "self.execution.assert_idle(connection)", "self.journal.read_view_from_connection(connection).active_run()"):
        if required not in scope_guard_text:
            violations.append(Violation(scope_guard_path, f"durable scope mutation guard missing {required!r}"))
    for forbidden in ("ExecutionCoordinator", ".active_run()"):
        if forbidden in state_text:
            violations.append(
                Violation(
                    state_path,
                    f"LocalState must delegate mutation admission instead of knowing execution/run internals: {forbidden!r}",
                )
            )

    for required in ('os.environ.get("UV_FLEET_DB")', "CREATE TABLE IF NOT EXISTS exclusions"):
        if required not in exclusions_text:
            violations.append(Violation(exclusions_path, f"SQLite exclusion persistence missing {required!r}"))
    for required in ("CREATE TABLE IF NOT EXISTS state_metadata", "def read_durable_revision(", "def require_durable_revision("):
        if required not in durable_revision_text:
            violations.append(Violation(durable_revision_path, f"durable revision persistence missing {required!r}"))
    if "state = self._state.read_view()" not in fleet_text or "self._repositories.list(state)" not in fleet_text:
        violations.append(Violation(fleet_path, "FleetSnapshot must derive repository scope and journal projections from one SQLite read cut"))

    direct_operation_route = PYTHON_ROOT / "api" / "routes" / "operations.py"
    if direct_operation_route.exists():
        violations.append(Violation(direct_operation_route, "browser execution must use asynchronous fleet runs; do not restore a second direct-operation writer"))

    allowed_sqlite = {database_path, state_path, journal_path, journal_store_path, workflow_definition_path, workflow_execution_path, direct_attempt_path, direct_attempt_records_path, exclusions_path, durable_revision_path, lease_path}
    for path in PYTHON_ROOT.rglob("*.py"):
        if path in allowed_sqlite:
            continue
        text = path.read_text(encoding="utf-8")
        if "sqlite3" in text:
            violations.append(Violation(path, "SQLite access must stay inside the runtime persistence boundary"))
    return violations
