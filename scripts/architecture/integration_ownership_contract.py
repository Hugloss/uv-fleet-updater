from __future__ import annotations

from architecture.common import PYTHON_ROOT, ROOT, UX_ROOT, Violation


def check_recipe_integration_contract() -> list[Violation]:
    runner = PYTHON_ROOT / "integrations" / "recipes.py"
    text = runner.read_text(encoding="utf-8")
    violations: list[Violation] = []
    owners = {
        "recipe_command.py": ("prepare_recipe_command", "decode_recipe_payload"),
        "recipe_advisories.py": ("extract_security_findings",),
        "recipe_reporting.py": ("build_recipe_execution",),
    }
    for name, markers in owners.items():
        path = PYTHON_ROOT / "integrations" / name
        if not path.exists():
            violations.append(Violation(path, f"missing focused recipe owner {name}"))
            continue
        owner_text = path.read_text(encoding="utf-8")
        for marker in markers:
            if marker not in owner_text:
                violations.append(Violation(path, f"focused recipe owner must expose {marker}"))
    for forbidden in ("json.loads", "TemporaryDirectory", "SecurityFinding", "OperationReport("):
        if forbidden in text:
            violations.append(Violation(runner, f"UvRecipeRunner must stay orchestration-only; move {forbidden!r} to its focused owner"))
    return violations


def check_migration_integration_contract() -> list[Violation]:
    runner = PYTHON_ROOT / "integrations" / "migration.py"
    text = runner.read_text(encoding="utf-8")
    violations: list[Violation] = []
    for name in ("migration_plan.py", "migration_execution.py", "migration_git.py", "migration_reporting.py"):
        path = PYTHON_ROOT / "integrations" / name
        if not path.exists():
            violations.append(Violation(path, f"missing focused migration owner {name}"))
    for forbidden in ("run_command(", "raise ValueError", '"git", "switch"', "OperationReport("):
        if forbidden in text:
            violations.append(Violation(runner, f"MigrationRunner must remain orchestration-only; forbidden implementation detail {forbidden!r}"))
    errors = (PYTHON_ROOT / "core" / "errors.py").read_text(encoding="utf-8")
    for required in ("class MigrationPreconditionFailed", "class MigrationSourceUnsupported"):
        if required not in errors:
            violations.append(Violation(PYTHON_ROOT / "core" / "errors.py", f"typed migration failure missing: {required}"))
    return violations


def check_engine_operation_ownership() -> list[Violation]:
    violations: list[Violation] = []
    operations = PYTHON_ROOT / "engine" / "operations"
    forbidden_names = {"common.py", "utils.py", "helpers.py"}
    for path in PYTHON_ROOT.rglob("*.py"):
        if path.name in forbidden_names:
            violations.append(Violation(path, "aggregate helper/common modules are forbidden; split by one narrow responsibility"))
    required = {
        operations / "command_execution.py": "run_operation_command",
        operations / "readiness.py": "def readiness",
        operations / "validation.py": "def validate_repository",
        operations / "update_outcome.py": "def classify_update_outcome",
    }
    for path, marker in required.items():
        if not path.exists() or marker not in path.read_text(encoding="utf-8"):
            violations.append(Violation(path, f"focused engine operation owner must contain {marker}"))

    update_path = operations / "update.py"
    update_text = update_path.read_text(encoding="utf-8")
    for required_marker in ("UpdateEvidence(", "classify_update_outcome("):
        if required_marker not in update_text:
            violations.append(
                Violation(update_path, f"update execution must delegate result precedence to the pure outcome owner: missing {required_marker!r}")
            )
    for forbidden in ("def _validation_outcome(", "ReasonCode.TESTS_FAILED", "ReasonCode.VULNERABILITIES_FOUND", "ReasonCode.AUDIT_UNAVAILABLE"):
        if forbidden in update_text:
            violations.append(
                Violation(update_path, f"update.py must gather evidence, not own result precedence: forbidden {forbidden!r}")
            )
    return violations


def check_explanation_i18n_contract() -> list[Violation]:
    presentation = UX_ROOT / "domain" / "presentation" / "repositoryExplanations.ts"
    audit = ROOT / "ux" / "check-i18n-keys.mjs"
    violations: list[Violation] = []
    presentation_text = presentation.read_text(encoding="utf-8")
    if "switch (code)" in presentation_text or presentation_text.count("ReasonCodeValue.") > 0:
        violations.append(Violation(presentation, "ReasonCode translation keys must derive from the canonical naming convention, not a duplicated switch"))
    for marker in ("ExplanationTranslationKey", "`explanations.${code}.${field}`"):
        if marker not in presentation_text:
            violations.append(Violation(presentation, f"missing typed explanation-key convention marker {marker}"))
    audit_text = audit.read_text(encoding="utf-8")
    for marker in ("contracts.ReasonCode?.enum", '"what", "reason", "impact", "nextAction"'):
        if marker not in audit_text:
            violations.append(Violation(audit, "static i18n audit must verify every ReasonCode explanation field"))
    return violations


def check_architecture_contract_ownership() -> list[Violation]:
    violations: list[Violation] = []
    architecture_dir = ROOT / "scripts" / "architecture"
    required = {
        "source_shape_contract.py",
        "backend_boundary_contract.py",
        "frontend_base_contract.py",
        "ssot_base_contract.py",
        "policy_release_contract.py",
    }
    existing = {path.name for path in architecture_dir.glob("*_contract.py")}
    for name in sorted(required - existing):
        violations.append(Violation(architecture_dir / name, f"missing focused architecture contract owner {name}"))
    return violations
