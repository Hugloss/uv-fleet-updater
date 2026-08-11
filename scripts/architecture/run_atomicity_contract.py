from __future__ import annotations

from architecture.common import PYTHON_ROOT, ROOT, Violation


def check_atomic_run_contract() -> list[Violation]:
    """Run/workflow atomicity must be encoded structurally, not only exercised by timing tests."""
    violations: list[Violation] = []

    workflow_store = PYTHON_ROOT / "runtime" / "workflow_executions.py"
    workflow_text = workflow_store.read_text(encoding="utf-8")
    for required in (
        "def claim_current_step(",
        "workflow_step_fleet_run_id(",
        "WHERE workflow_run_id=? AND state_revision=?",
        "WorkflowExecutionStale",
    ):
        if required not in workflow_text:
            violations.append(Violation(workflow_store, f"missing atomic workflow CAS/claim invariant: {required}"))

    workflow_model = PYTHON_ROOT / "core" / "models" / "workflow.py"
    model_text = workflow_model.read_text(encoding="utf-8")
    for required in ("class WorkflowExecutionPlan", "state_revision: int"):
        if required not in model_text:
            violations.append(Violation(workflow_model, f"workflow execution must snapshot plan + revision: {required}"))

    journal = PYTHON_ROOT / "runtime" / "journal.py"
    journal_text = journal.read_text(encoding="utf-8")
    for required in ("FleetRunEventType.RUN_ADMITTED", "def terminalize_run(", "def request_cancel_in("):
        if required not in journal_text:
            violations.append(Violation(journal, f"missing atomic Journal run boundary: {required}"))
    for forbidden in ("def create_run(", "def capture_targets(", "def request_cancel(self", "def complete_run(", "def cancel_run(", "def fail_run("):
        if forbidden in journal_text:
            violations.append(Violation(journal, f"split run admission is forbidden: {forbidden}"))

    run_manager = PYTHON_ROOT / "services" / "run_manager.py"
    manager_text = run_manager.read_text(encoding="utf-8")
    for required in ("fleet_run_id: str | None = None", "self._journal.admit_run_in(", "request_cancel_with(", "self._journal.terminalize_run("):
        if required not in manager_text:
            violations.append(Violation(run_manager, f"FleetRunManager must use idempotent/atomic admission: {required}"))


    lease_contract = PYTHON_ROOT / "runtime" / "execution" / "lease_contract.py"
    coordinator = PYTHON_ROOT / "runtime" / "execution" / "coordinator.py"
    sqlite_lease = PYTHON_ROOT / "runtime" / "execution" / "sqlite_lease.py"
    for path in (lease_contract, coordinator, sqlite_lease):
        text = path.read_text(encoding="utf-8")
        if "def request_cancel(self" in text:
            violations.append(Violation(path, "non-atomic cancellation escape hatch must not exist; use request_cancel_with"))
        if "request_cancel_with" not in text:
            violations.append(Violation(path, "atomic cancellation boundary request_cancel_with is required"))

    target_execution = PYTHON_ROOT / "services" / "fleet_target_execution.py"
    target_text = target_execution.read_text(encoding="utf-8")
    claim = target_text.find("self._journal.claim_repository(")
    effect_start = target_text.find("self._journal.start_repository_effect(")
    side_effect = target_text.find("self._executor.run_fleet(")
    if claim < 0 or effect_start < 0 or side_effect < 0 or not (claim < effect_start < side_effect):
        violations.append(Violation(target_execution, "repository claim and effect-start facts must precede capability side effects in order"))

    fleet_execution = PYTHON_ROOT / "services" / "fleet_run_execution.py"
    if "self._journal.terminalize_run(" not in fleet_execution.read_text(encoding="utf-8"):
        violations.append(Violation(fleet_execution, "run completion/cancel/failure must use serialized terminalization"))

    database = PYTHON_ROOT / "runtime" / "database.py"
    db_text = database.read_text(encoding="utf-8")
    if "state_revision INTEGER NOT NULL DEFAULT 0" not in db_text:
        violations.append(Violation(database, "workflow executions need durable CAS revision state"))
    if "REFERENCES workflow_definitions" in db_text.split("CREATE TABLE IF NOT EXISTS workflow_executions", 1)[1].split(");", 1)[0]:
        violations.append(Violation(database, "running workflow executions must not cascade with mutable definition deletion"))

    tests = ROOT / "tests" / "unit" / "test_phase91_97_atomic_runs.py"
    if not tests.exists():
        violations.append(Violation(tests, "atomic run concurrency/adversarial regression suite is required"))

    agents = ROOT / "AGENTS.md"
    if "Atomic run guarantees" not in agents.read_text(encoding="utf-8"):
        violations.append(Violation(agents, "AGENTS.md must preserve the atomic-run rationale for future agents"))

    return violations
