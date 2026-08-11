from __future__ import annotations

from architecture.common import PYTHON_ROOT, ROOT, UX_ROOT, Violation


def check_recovery_reconciliation_contract() -> list[Violation]:
    """Recovery must classify evidence before retry/acknowledgement and remain non-destructive by default."""
    violations: list[Violation] = []

    vocabulary = PYTHON_ROOT / "core" / "vocabulary" / "operation.py"
    vocabulary_text = vocabulary.read_text(encoding="utf-8")
    for token in ("CONFIRMED_APPLIED", "CONFIRMED_NOT_APPLIED", "PARTIALLY_APPLIED", "INDETERMINATE"):
        if token not in vocabulary_text:
            violations.append(Violation(vocabulary, f"reconciliation outcome is missing: {token}"))

    attempts = PYTHON_ROOT / "runtime" / "direct_attempts.py"
    attempts_text = attempts.read_text(encoding="utf-8")
    for token in ("baseline_json", "reconciliation_json", "record_version", "expected_revision"):
        if token not in attempts_text:
            violations.append(Violation(attempts, f"durable recovery state/CAS is missing: {token}"))
    acknowledgement_block = attempts_text[attempts_text.find("def acknowledge"):attempts_text.find("def get", attempts_text.find("def acknowledge"))]
    if "EffectAttemptStatus.OUTCOME_UNKNOWN" in acknowledgement_block:
        violations.append(Violation(attempts, "manual acknowledgement must not bypass evidence reconciliation"))

    executor = PYTHON_ROOT / "services" / "capability_executor.py"
    executor_text = executor.read_text(encoding="utf-8")
    if executor_text.find("baseline = fingerprint(repository)") > executor_text.find("self._direct_attempts.begin("):
        violations.append(Violation(executor, "direct effects must capture baseline before durable attempt admission"))
    for token in ("FaultPoint.AFTER_DIRECT_ATTEMPT_CLAIM", "FaultPoint.AFTER_OPERATION_COMMIT"):
        if token not in executor_text:
            violations.append(Violation(executor, f"deterministic fault boundary missing: {token}"))

    journal = PYTHON_ROOT / "runtime" / "journal.py"
    if "baseline: RepositoryStateFingerprint" not in journal.read_text(encoding="utf-8"):
        violations.append(Violation(journal, "Fleet repository-start facts must carry pre-effect baseline evidence"))

    recovery = PYTHON_ROOT / "services" / "run_recovery.py"
    recovery_text = recovery.read_text(encoding="utf-8")
    for token in ("RepositoryReconciler", "CONFIRMED_NOT_APPLIED", "self._reconciler.reconcile("):
        if token not in recovery_text:
            violations.append(Violation(recovery, f"Fleet restart recovery must use evidence reconciliation: {token}"))

    auditor = PYTHON_ROOT / "services" / "invariant_auditor.py"
    auditor_text = auditor.read_text(encoding="utf-8")
    if any(token in auditor_text for token in ("DELETE FROM", "UPDATE ", "INSERT INTO")):
        violations.append(Violation(auditor, "system invariant auditing must remain read-only"))
    for token in ("def audit(", "def repair_plan(", "inspect-repository"):
        if token not in auditor_text:
            violations.append(Violation(auditor, f"invariant/repair-plan contract is missing: {token}"))
    if "force" in auditor_text.lower() and "force-released" not in auditor_text:
        violations.append(Violation(auditor, "recovery must not grow a generic force-fix engine"))

    api = PYTHON_ROOT / "api" / "routes" / "recovery.py"
    if not api.exists():
        violations.append(Violation(api, "operator recovery API is required"))

    page = UX_ROOT / "app" / "pages" / "RecoveryPage.tsx"
    component = UX_ROOT / "features" / "recovery" / "components" / "RecoveryCenter.tsx"
    for path in (page, component):
        if not path.exists():
            violations.append(Violation(path, "recovery UX surface is required"))
    if component.exists() and "requires_operator" not in component.read_text(encoding="utf-8"):
        violations.append(Violation(component, "manual recovery acknowledgement must follow typed reconciliation evidence"))

    tests = ROOT / "tests" / "unit" / "test_recovery_reconciliation.py"
    if not tests.exists():
        violations.append(Violation(tests, "evidence-based recovery/fault-injection regression suite is required"))

    agents_text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    readme_text = (ROOT / "README.md").read_text(encoding="utf-8")
    for token in (
        "Do not claim exactly-once external effects",
        "Do not automatically rollback uncertain repository state",
        "Do not add a generic repair engine",
        "Reconcile before manual acknowledgement",
    ):
        if token not in agents_text:
            violations.append(Violation(ROOT / "AGENTS.md", f"recovery anti-drift rationale missing: {token}"))
        if token not in readme_text:
            violations.append(Violation(ROOT / "README.md", f"recovery anti-drift rationale missing: {token}"))

    return violations
