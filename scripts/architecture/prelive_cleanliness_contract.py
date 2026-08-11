from __future__ import annotations

from architecture.common import PYTHON_ROOT, ROOT, UX_ROOT, Violation


def check_prelive_cleanliness_contract() -> list[Violation]:
    violations: list[Violation] = []
    database = PYTHON_ROOT / "runtime" / "database.py"
    database_text = database.read_text(encoding="utf-8")
    if "DATABASE_SCHEMA_VERSION = 1" not in database_text:
        violations.append(Violation(database, "pre-live persistence must expose one current genesis schema version"))
    for forbidden in ("ALTER TABLE", "schema_migrations", "migrate_schema", "upgrade_schema"):
        if forbidden in database_text:
            violations.append(Violation(database, f"pre-live database must not carry migration machinery: {forbidden!r}"))

    operation = PYTHON_ROOT / "core" / "models" / "operation.py"
    operation_text = operation.read_text(encoding="utf-8")
    if "schema_version" in operation_text or "OPERATION_SCHEMA_VERSION" in operation_text:
        violations.append(Violation(operation, "pre-live OperationReport must not carry a compatibility schema-version field"))

    forbidden_files = {
        ROOT / "scripts" / "stamp_api_types.py",
        ROOT / "tests" / "helpers.py",
        ROOT / "tests" / "support.py",
    }
    for path in forbidden_files:
        if path.exists():
            violations.append(Violation(path, "obsolete wrapper/aggregate support surface must be deleted, not retained"))

    for root in (PYTHON_ROOT, UX_ROOT):
        for path in root.rglob("*"):
            if not path.is_file() or path.suffix not in {".py", ".ts", ".tsx", ".js", ".mjs"}:
                continue
            lowered = path.name.lower()
            if any(token in lowered for token in ("compat", "legacy", "shim")):
                violations.append(Violation(path, "pre-live source filenames must describe current ownership, not compatibility history"))
            text = path.read_text(encoding="utf-8", errors="ignore")
            if "Compatibility wrapper" in text or "deprecated=True" in text:
                violations.append(Violation(path, "pre-live source must remove compatibility/deprecation wrappers outright"))

    scripts_root = ROOT / "scripts"
    for path in scripts_root.iterdir():
        if not path.is_file() or path.suffix not in {".py", ".sh", ".js", ".mjs"}:
            continue
        lowered = path.name.lower()
        if any(token in lowered for token in ("compat", "legacy", "shim")):
            violations.append(Violation(path, "pre-live script filenames must describe current ownership, not compatibility history"))
        text = path.read_text(encoding="utf-8", errors="ignore")
        if "Compatibility wrapper" in text:
            violations.append(Violation(path, "pre-live scripts must remove compatibility wrappers outright"))
    return violations
