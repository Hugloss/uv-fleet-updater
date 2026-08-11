from __future__ import annotations

from architecture.common import PYTHON_ROOT, ROOT, UX_ROOT, Violation



def check_contributor_contract() -> list[Violation]:
    violations: list[Violation] = []
    agents = ROOT / "AGENTS.md"
    if len(agents.read_text(encoding="utf-8").splitlines()) > 160:
        violations.append(Violation(agents, "top-level AGENTS.md must remain a short start-here contract"))


    agents_text = agents.read_text(encoding="utf-8")
    readme = ROOT / "README.md"
    readme_text = readme.read_text(encoding="utf-8")
    for token in (
        "ExecutionCommitBoundary",
        "Keep the Journal hash chain",
        "Keep SQLite lease authority",
        "Rejected simplifications",
        "Architecture changes require documentation changes",
        "ApplicationRuntime",
        "FleetRunFailure",
        "httpTransport.ts",
        "VERSION` is the release identity SSOT",
        "UvRecipeRunner",
        "ReasonCode explanation translation keys",
        "Workflow advancement decides from one `FleetRunDetail` observation",
        "Atomic run guarantees",
        "At-most-once automatic replay",
        "Pre-live clean repo",
        "cli_runtime_*",
        "there is no umbrella hardening contract",
    ):
        if token not in agents_text:
            violations.append(Violation(agents, f"agent drift-prevention contract is missing {token!r}"))
    for token in (
        "Why some apparently simpler designs are intentionally rejected",
        "uv run uv-fleet dev capability scaffold",
        "uv run uv-fleet dev architecture explain EXEC-001",
        "uv run uv-fleet dev projection-profile",
        "ApplicationRuntime",
        "WorkflowScheduler",
        "FleetRunFailure",
        "httpTransport.ts",
        "Focused integration and release ownership",
        "make release-stamp",
        "recipe_advisories",
        "Crash-safe run consistency",
        "at-most-once automatic side-effect execution",
        "RUN_ADMITTED",
        "Pre-live clean-repository policy",
        "DATABASE_SCHEMA_VERSION = 1",
        "PRELIVE-001",
        "FE-001`–`FE-010",
    ):
        if token not in readme_text:
            violations.append(Violation(readme, f"README architecture rationale/tooling is missing {token!r}"))

    docs = ROOT / "docs" / "development"
    for name in (
        "CODE_TOUR.md", "WRITE_PATH.md", "READ_PATH.md", "SSOT.md", "ENGINE.md",
        "ADDING_A_CAPABILITY.md", "ADDING_AN_API.md", "GENERATED_FILES.md", "DEBUGGING.md", "GLOSSARY.md",
        "ARCHITECTURE_DECISIONS.md",
    ):
        path = docs / name
        if not path.exists():
            violations.append(Violation(path, "required junior contributor guide is missing"))

    decisions = docs / "ARCHITECTURE_DECISIONS.md"
    if decisions.exists():
        decisions_text = decisions.read_text(encoding="utf-8")
        for token in (
            "AD-001 — Journal facts are append-only and hash-linked",
            "AD-002 — Execution leases remain SQLite-backed",
            "AD-003 — Adapter completion does not authorize a commit",
            "AD-004 — Capability policy and effects stay separated",
            "AD-006 — Projection performance is revision-aware, not authority-cached",
            "AD-007 — Read and mutation concurrency remain separate",
            "AD-008 — Frontend import governance stays strict",
            "AD-010 — Architecture rules teach as well as reject",
            "AD-011 — One process composition root",
            "AD-012 — Background worker lifetime is runtime-owned",
            "AD-013 — Asynchronous failures remain structured facts",
            "AD-014 — Frontend endpoint mapping is not transport policy",
            "AD-015 — Campaign dispatcher stays thin",
            "AD-022 — VERSION is the release identity SSOT",
            "AD-023 — Recipe integration has focused effect/interpretation owners",
            "AD-024 — Automatic migration is an explicit local transaction",
            "AD-025 — Aggregate Python helper modules are forbidden",
            "AD-026 — Explanation localization follows generated ReasonCode vocabulary",
            "AD-027 — Architecture contract modules have focused ownership",
            "AD-028 — Workflow advancement uses one FleetRun observation",
            "AD-029 — Workflow steps use durable deterministic claims",
            "AD-030 — Workflow execution transitions are compare-and-set",
            "AD-031 — Workflow executions snapshot their executable plan",
            "AD-032 — FleetRun admission is one immutable fact",
            "AD-033 — Fixed FleetRun identities are idempotent",
            "AD-034 — Repository and terminal facts are atomic claims",
            "AD-035 — Cancellation fact and lease flag are one transaction",
            "AD-051 — Pre-live persistence has one genesis schema",
            "AD-052 — Removed internal surfaces are deleted, not wrapped",
            "AD-053 — Stateful CLI behavior has focused command owners",
            "AD-054 — Frontend governance rules are independently owned",
            "AD-055 — There is no generic hardening umbrella",
            "AD-056 — Test setup follows the same narrow-ownership rule",
            "AD-057 — Architecture guards describe current invariants, not deleted-history catalogs",
        ):
            if token not in decisions_text:
                violations.append(Violation(decisions, f"architecture decision record is missing {token!r}"))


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
