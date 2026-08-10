from __future__ import annotations

from architecture.common import PYTHON_ROOT, ROOT, Violation


def check_contributor_contract() -> list[Violation]:
    violations: list[Violation] = []
    agents = ROOT / "AGENTS.md"
    if len(agents.read_text(encoding="utf-8").splitlines()) > 160:
        violations.append(Violation(agents, "top-level AGENTS.md must remain a short start-here contract"))

    required_docs = (
        "CODE_TOUR.md",
        "WRITE_PATH.md",
        "READ_PATH.md",
        "SSOT.md",
        "ENGINE.md",
        "ADDING_A_CAPABILITY.md",
        "ADDING_AN_API.md",
        "GENERATED_FILES.md",
        "DEBUGGING.md",
        "GLOSSARY.md",
    )
    docs = ROOT / "docs" / "development"
    for name in required_docs:
        path = docs / name
        if not path.exists():
            violations.append(Violation(path, "required junior contributor guide is missing"))

    launcher = PYTHON_ROOT / "engine" / "uv-fleet-updater.sh"
    if len(launcher.read_text(encoding="utf-8").splitlines()) > 80:
        violations.append(Violation(launcher, "engine launcher must remain thin; logic belongs in focused modules"))
    shell_root = PYTHON_ROOT / "engine" / "shell"
    for path in shell_root.glob("*.sh"):
        if len(path.read_text(encoding="utf-8").splitlines()) > 500:
            violations.append(Violation(path, "standalone engine shell module is too large for safe ownership"))

    projection_root = PYTHON_ROOT / "core" / "projections"
    expected_projection_modules = {"explanation.py", "repository.py", "attention.py", "review.py", "provenance.py", "fleet.py"}
    missing = expected_projection_modules - {path.name for path in projection_root.glob("*.py")}
    for name in sorted(missing):
        violations.append(Violation(projection_root / name, "projection ownership module is missing"))

    vocabulary_root = PYTHON_ROOT / "core" / "vocabulary"
    if (PYTHON_ROOT / "core" / "models" / "enums.py").exists():
        violations.append(Violation(PYTHON_ROOT / "core" / "models" / "enums.py", "monolithic enum vocabulary must not return"))
    if not vocabulary_root.exists():
        violations.append(Violation(vocabulary_root, "domain vocabulary must remain decomposed"))

    coordinator = PYTHON_ROOT / "runtime" / "coordinator.py"
    if "class ExecutionCoordinator" not in coordinator.read_text(encoding="utf-8"):
        violations.append(Violation(coordinator, "services need the execution coordinator facade"))

    return violations
