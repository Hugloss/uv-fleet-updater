from __future__ import annotations

from architecture.common import PYTHON_ROOT, ROOT, UX_ROOT, Violation


def check_contributor_contract() -> list[Violation]:
    violations: list[Violation] = []
    for name in ("AGENTS.md", "README.md"):
        path = ROOT / name
        if not path.is_file():
            violations.append(Violation(path, "missing contributor entry point"))

    docs = ROOT / "docs" / "development"
    for name in (
        "CODE_TOUR.md", "WRITE_PATH.md", "READ_PATH.md", "SSOT.md", "ENGINE.md",
        "ADDING_A_CAPABILITY.md", "ADDING_AN_API.md", "GENERATED_FILES.md", "DEBUGGING.md", "GLOSSARY.md",
        "ARCHITECTURE_DECISIONS.md",
    ):
        path = docs / name
        if not path.exists():
            violations.append(Violation(path, "required junior contributor guide is missing"))

    engine = PYTHON_ROOT / "engine"
    required_engine = {"command.py", "context.py", "git.py", "project.py", "reporting.py", "runner.py"}
    missing_engine = required_engine - {path.name for path in engine.glob("*.py")}
    for name in sorted(missing_engine):
        violations.append(Violation(engine / name, "native Python engine ownership module is missing"))

    projection_root = PYTHON_ROOT / "core" / "projections"
    expected_projection_modules = {"explanation.py", "repository.py", "attention.py", "review.py", "provenance.py", "fleet.py"}
    missing = expected_projection_modules - {path.name for path in projection_root.glob("*.py")}
    for name in sorted(missing):
        violations.append(Violation(projection_root / name, "projection ownership module is missing"))

    if (PYTHON_ROOT / "core" / "models" / "enums.py").exists():
        violations.append(Violation(PYTHON_ROOT / "core" / "models" / "enums.py", "monolithic enum vocabulary must not return"))
    if not (PYTHON_ROOT / "core" / "vocabulary").exists():
        violations.append(Violation(PYTHON_ROOT / "core" / "vocabulary", "domain vocabulary must remain decomposed"))

    if not (PYTHON_ROOT / "services" / "capability_executor.py").exists():
        violations.append(Violation(PYTHON_ROOT / "services" / "capability_executor.py", "CapabilityExecutor must own one-repository execution"))
    if not (PYTHON_ROOT / "runtime" / "execution" / "coordinator.py").exists():
        violations.append(Violation(PYTHON_ROOT / "runtime" / "execution" / "coordinator.py", "execution coordinator facade is missing"))

    developer = PYTHON_ROOT / "services" / "developer.py"
    cli = PYTHON_ROOT / "cli.py"
    cli_parser = PYTHON_ROOT / "cli_parser.py"
    cli_developer = PYTHON_ROOT / "cli_developer.py"
    if not developer.exists() or "def architecture_report(" not in developer.read_text(encoding="utf-8"):
        violations.append(Violation(developer, "developer architecture self-inspection report is missing"))
    cli_command_text = cli_parser.read_text(encoding="utf-8") + cli_developer.read_text(encoding="utf-8")
    if 'dev_subparsers.add_parser("architecture"' not in cli_command_text:
        violations.append(Violation(cli_parser, "CLI must expose `uv-fleet dev architecture`"))
    for token in (
        'choices=("report", "list", "explain")',
        'dev_subparsers.add_parser("capability"',
        'projection_profile = dev_subparsers.add_parser(',
    ):
        if token not in cli_command_text:
            violations.append(Violation(cli, f"developer self-service command missing {token!r}"))
    architecture_rules = PYTHON_ROOT / "services" / "architecture_rules.py"
    capability_developer = PYTHON_ROOT / "services" / "capability_developer.py"
    if "ARCHITECTURE_RULES" not in architecture_rules.read_text(encoding="utf-8"):
        violations.append(Violation(architecture_rules, "explainable architecture-rule registry is missing"))
    if "def scaffold_capability(" not in capability_developer.read_text(encoding="utf-8"):
        violations.append(Violation(capability_developer, "capability golden-path scaffolder is missing"))


    for relative in (
        "app/ApiClientProvider.tsx",
        "app/FleetRunProvider.tsx",
        "domain/api/contracts.ts",
        "domain/concurrency/MutationController.ts",
        "domain/mutations/WriteCommandResult.ts",
        "app/diagnostics/appDiagnosticStore.ts",
        "app/diagnostics/diagnosticRedaction.ts",
        "features/fleet/hooks/useFleetSnapshot.ts",
        "features/history/hooks/useRunHistoryList.ts",
        "features/history/hooks/useRunDetail.ts",
    ):
        path = UX_ROOT / relative
        if not path.exists():
            violations.append(Violation(path, "layered frontend architecture module is missing"))
    return violations
