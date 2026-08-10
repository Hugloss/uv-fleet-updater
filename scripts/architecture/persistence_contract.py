from __future__ import annotations

from architecture.common import PYTHON_ROOT, Violation


def check_sqlite_persistence_contract() -> list[Violation]:
    violations: list[Violation] = []
    database_path = PYTHON_ROOT / "runtime" / "database.py"
    state_path = PYTHON_ROOT / "runtime" / "state.py"
    journal_path = PYTHON_ROOT / "runtime" / "journal.py"
    execution_path = PYTHON_ROOT / "runtime" / "execution.py"
    workflow_path = PYTHON_ROOT / "runtime" / "workflows.py"
    exclusions_path = PYTHON_ROOT / "integrations" / "exclusions.py"
    fleet_path = PYTHON_ROOT / "services" / "fleet.py"

    database_text = database_path.read_text(encoding="utf-8")
    state_text = state_path.read_text(encoding="utf-8")
    journal_text = journal_path.read_text(encoding="utf-8")
    exclusions_text = exclusions_path.read_text(encoding="utf-8")
    fleet_text = fleet_path.read_text(encoding="utf-8")

    for required in (
        "class LocalDatabase",
        'connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")',
        'connection.execute("PRAGMA journal_mode = WAL")',
        "CREATE TABLE IF NOT EXISTS locations",
        "CREATE TABLE IF NOT EXISTS journal_entries",
        "CREATE TABLE IF NOT EXISTS execution_lease",
        "CREATE TABLE IF NOT EXISTS workflow_definitions",
        "CREATE TABLE IF NOT EXISTS workflow_executions",
        "advance_state_revision(connection)",
        "PRAGMA user_version",
    ):
        if required not in database_text:
            violations.append(Violation(database_path, f"SQLite persistence boundary missing {required!r}"))

    for required in (
        "class LocalStateReadView",
        "class LocalState",
        "with self.database.transaction() as connection:",
        "read_state_revision(connection)",
        "read_exclusions(connection)",
        "read_journal_view(connection, self.database.session_id)",
        "MappingProxyType",
        "self._require_idle(connection)",
    ):
        if required not in state_text:
            violations.append(Violation(state_path, f"transactional state read/write boundary missing {required!r}"))

    for required in (
        'kind IN (\'OPERATION\', \'RUN_EVENT\', \'FLEET_OPERATION\')',
        "INSERT INTO journal_entries",
    ):
        if required not in database_text + journal_text:
            violations.append(Violation(journal_path, f"durable append-only journal missing {required!r}"))

    for required in (
        "class StandaloneSQLiteExclusionStore",
        'os.environ.get("UV_FLEET_DB")',
        "CREATE TABLE IF NOT EXISTS state_metadata",
        "CREATE TABLE IF NOT EXISTS exclusions",
        "advance_state_revision(connection)",
    ):
        if required not in exclusions_text:
            violations.append(Violation(exclusions_path, f"shared SQLite exclusion adapter missing {required!r}"))
    for forbidden in ("FileExclusionStore", "UV_FLEET_EXCLUSIONS_FILE", "exclusions.json"):
        if forbidden in exclusions_text:
            violations.append(Violation(exclusions_path, f"legacy exclusion persistence must not return: {forbidden!r}"))

    if "state = self._state.read_view()" not in fleet_text or "self._repositories.list(state)" not in fleet_text:
        violations.append(
            Violation(
                fleet_path,
                "FleetSnapshot must derive repository scope and journal projections from one SQLite read cut",
            )
        )


    direct_operation_route = PYTHON_ROOT / "api" / "routes" / "operations.py"
    if direct_operation_route.exists():
        violations.append(
            Violation(
                direct_operation_route,
                "browser execution must use asynchronous fleet runs; do not restore a second direct-operation writer",
            )
        )

    if (PYTHON_ROOT / "runtime" / "locations.py").exists():
        violations.append(Violation(PYTHON_ROOT / "runtime" / "locations.py", "locations must live in the single SQLite LocalState boundary"))

    for path in PYTHON_ROOT.rglob("*.py"):
        if path in {database_path, state_path, journal_path, execution_path, workflow_path, exclusions_path} or "engine" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        if "sqlite3" in text:
            violations.append(Violation(path, "SQLite access must stay inside the persistence boundary"))
        for forbidden in ("SessionLocationStore", "SessionJournal", "FileExclusionStore"):
            if forbidden in text:
                violations.append(Violation(path, f"pre-SQLite runtime type must not return: {forbidden}"))
    return violations
