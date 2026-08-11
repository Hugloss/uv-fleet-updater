from __future__ import annotations

from architecture.common import PYTHON_ROOT, ROOT, Violation


def check_runtime_lifecycle_contract() -> list[Violation]:
    """Graceful shutdown and direct effects must share the durable atomicity model."""
    violations: list[Violation] = []

    supervisor = PYTHON_ROOT / "runtime" / "execution" / "run_supervisor.py"
    supervisor_text = supervisor.read_text(encoding="utf-8")
    for required in (
        "class RunSupervisorState",
        "ACCEPTING",
        "QUIESCING",
        "CLOSED",
        "def quiesce(",
        "cancel_futures=False",
        "RuntimeQuiescing",
    ):
        if required not in supervisor_text:
            violations.append(Violation(supervisor, f"runtime supervisor quiescence invariant missing: {required}"))
    if "self._pool = self._new_pool()" in supervisor_text:
        violations.append(Violation(supervisor, "a closed run supervisor must never reopen itself"))

    application = PYTHON_ROOT / "application.py"
    app_text = application.read_text(encoding="utf-8")
    ordered = (
        "self.workflow_scheduler.stop()",
        "self.runs.quiesce()",
        "self.runs.cancel_active_for_shutdown()",
        "self.runs.shutdown(wait=True)",
        "self.lifecycle.close()",
    )
    positions = [app_text.find(item) for item in ordered]
    if any(position < 0 for position in positions) or positions != sorted(positions):
        violations.append(Violation(application, "shutdown must stop scheduling, quiesce admission, durably cancel, drain workers, then close"))
    if "Runtime cannot restart background work" not in app_text:
        violations.append(Violation(application, "quiescing/closed runtimes must reject background scheduler restart"))

    database = PYTHON_ROOT / "runtime" / "database.py"
    if "CREATE TABLE IF NOT EXISTS direct_operation_attempts" not in database.read_text(encoding="utf-8"):
        violations.append(Violation(database, "direct execution needs a durable pre-effect attempt ledger"))

    attempts = PYTHON_ROOT / "runtime" / "direct_attempts.py"
    attempt_records = PYTHON_ROOT / "runtime" / "direct_attempt_records.py"
    attempt_text = attempts.read_text(encoding="utf-8") + attempt_records.read_text(encoding="utf-8")
    for required in (
        "class DirectOperationAttemptStore",
        "DirectAttemptStatus.OUTCOME_UNKNOWN",
        "DirectEffectQuarantined",
        "CommandSafety.READ_ONLY",
        "def acknowledge(",
    ):
        if required not in attempt_text:
            violations.append(Violation(attempts, f"direct-effect quarantine invariant missing: {required}"))

    executor = PYTHON_ROOT / "services" / "capability_executor.py"
    executor_text = executor.read_text(encoding="utf-8")
    claim = executor_text.find("self._direct_attempts.begin(")
    execute = executor_text.find("result = self._run_and_commit(")
    complete = executor_text.find("self._direct_attempts.complete(")
    if claim < 0 or execute < 0 or complete < 0 or not (claim < execute < complete):
        violations.append(Violation(executor, "direct attempt claim must precede effects and completion must follow canonical commit"))
    if "self._direct_attempts.mark_unknown(" not in executor_text:
        violations.append(Violation(executor, "direct execution failures must preserve outcome-unknown attempt state"))
    if "DirectOperationAttemptStore | None" in executor_text or "if self._direct_attempts is not None" in executor_text:
        violations.append(Violation(executor, "direct attempt ownership must be mandatory; no executor bypass may exist"))

    recovery = PYTHON_ROOT / "services" / "direct_attempt_recovery.py"
    recovery_text = recovery.read_text(encoding="utf-8")
    for required in ("self._journal.operation(attempt.operation_id)", "mark_unknown(", "complete("):
        if required not in recovery_text:
            violations.append(Violation(recovery, f"direct-attempt restart reconciliation missing: {required}"))

    capability = PYTHON_ROOT / "core" / "capability_model.py"
    capability_text = capability.read_text(encoding="utf-8")
    if "safety: CommandSafety\n" not in capability_text or "safety: CommandSafety =" in capability_text:
        violations.append(Violation(capability, "every capability must explicitly declare its effect safety class"))

    cli_parser = PYTHON_ROOT / "cli_parser.py"
    parser_text = cli_parser.read_text(encoding="utf-8")
    for required in ('"direct-attempts"', '"acknowledge-attempt"', '"--safety"'):
        if required not in parser_text:
            violations.append(Violation(cli_parser, f"operator/contributor recovery path missing: {required}"))

    tests = ROOT / "tests" / "unit" / "test_phase105_111_atomic_runtime.py"
    if not tests.exists():
        violations.append(Violation(tests, "runtime quiescence/direct-attempt regression suite is required"))

    agents = ROOT / "AGENTS.md"
    agents_text = agents.read_text(encoding="utf-8")
    for required in ("Graceful shutdown is a transaction", "Direct-effect quarantine"):
        if required not in agents_text:
            violations.append(Violation(agents, f"AGENTS.md must preserve runtime atomicity rationale: {required}"))

    return violations
