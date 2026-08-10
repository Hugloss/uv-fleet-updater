from __future__ import annotations

from architecture.common import PYTHON_ROOT, ROOT, UX_ROOT, Violation


REMOVED_PATHS = (
    "src/uv_fleet/engine/uv-fleet-updater.sh",
    "src/uv_fleet/engine/shell",
    "src/uv_fleet/engine/generated/state-vocabulary.json",
    "src/uv_fleet/services/operations.py",
    "src/uv_fleet/services/fleet_execution.py",
    "src/uv_fleet/integrations/product_runner.py",
    "src/uv_fleet/core/ports/operation_runner.py",
    "tests/legacy-test.sh",
    "mani",
    "install.sh",
    "uninstall.sh",
    "doctor.sh",
    "ux/src/features/overview/hooks/useOverviewData.ts",
    "ux/src/features/fleet/hooks/useFleetData.ts",
    "ux/src/features/history/hooks/useRunHistory.ts",
    "ux/src/features/tools/hooks/useToolsData.ts",
    "ux/src/features/settings/hooks/useSettingsData.ts",
    "ux/src/features/runs/hooks/useRunMonitor.ts",
    "ux/src/api/client.ts",
    "ux/src/api/models.ts",
    "ux/src/app/apiErrors.ts",
)


def check_contributor_contract() -> list[Violation]:
    violations: list[Violation] = []
    agents = ROOT / "AGENTS.md"
    if len(agents.read_text(encoding="utf-8").splitlines()) > 160:
        violations.append(Violation(agents, "top-level AGENTS.md must remain a short start-here contract"))

    docs = ROOT / "docs" / "development"
    for name in (
        "CODE_TOUR.md", "WRITE_PATH.md", "READ_PATH.md", "SSOT.md", "ENGINE.md",
        "ADDING_A_CAPABILITY.md", "ADDING_AN_API.md", "GENERATED_FILES.md", "DEBUGGING.md", "GLOSSARY.md",
    ):
        path = docs / name
        if not path.exists():
            violations.append(Violation(path, "required junior contributor guide is missing"))

    for relative in REMOVED_PATHS:
        path = ROOT / relative
        if path.exists():
            violations.append(Violation(path, "deleted compatibility/legacy architecture must not return"))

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
    if not developer.exists() or "def architecture_report(" not in developer.read_text(encoding="utf-8"):
        violations.append(Violation(developer, "developer architecture self-inspection report is missing"))
    if 'dev_subparsers.add_parser("architecture"' not in cli.read_text(encoding="utf-8"):
        violations.append(Violation(cli, "CLI must expose `uv-fleet dev architecture`"))

    for relative in (
        "features/overview/hooks/useOverviewData.ts",
        "features/fleet/hooks/useFleetData.ts",
        "features/history/hooks/useRunHistory.ts",
        "features/tools/hooks/useToolsData.ts",
        "features/settings/hooks/useSettingsData.ts",
        "features/runs/hooks/useRunMonitor.ts",
    ):
        path = UX_ROOT / relative
        if path.exists():
            violations.append(Violation(path, "frontend aggregator/controller hooks are forbidden"))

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
