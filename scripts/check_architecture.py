#!/usr/bin/env python3
from __future__ import annotations

import ast
import hashlib
import json
import re
import sys
import tomllib
from pathlib import Path

from architecture.common import PYTHON_ROOT, ROOT, UX_ROOT, Violation
from architecture.automation_contract import check_automation_campaign_contract
from architecture.capability_contract import check_capability_registry_contract
from architecture.contributor_contract import check_contributor_contract
from architecture.execution_contract import check_execution_contract
from architecture.explanation_contract import check_explanation_ssot_contract
from architecture.lineage_contract import check_run_lineage_contract
from architecture.history_contract import check_history_contract
from architecture.journal_contract import check_journal_contract
from architecture.junior_ux_contract import check_junior_ux_contract
from architecture.persistence_contract import check_sqlite_persistence_contract
from architecture.policy_contract import check_policy_provenance_contract
from architecture.provenance_contract import check_provenance_contract
from architecture.product_contract import check_product_workflow_contract
from architecture.snapshot_contract import check_snapshot_projection_contract
from architecture.state_contract import check_typed_state_contract

PYTHON_SOURCE_MAX = 600
PYTHON_TEST_MAX = 600
PYTHON_FUNCTION_MAX = 70
PYTHON_CLASS_MAX = 220
UX_SOURCE_MAX = 600
UX_TEST_MAX = 600
CSS_MAX = 600
SHELL_SOURCE_MAX = 600



def physical_lines(path: Path) -> int:
    return len(path.read_text(encoding="utf-8").splitlines())


def check_file_sizes() -> list[Violation]:
    violations: list[Violation] = []
    python_sources = list(PYTHON_ROOT.rglob("*.py")) + list((ROOT / "scripts").glob("*.py"))
    for path in python_sources:
        if "engine" in path.parts:
            continue
        if physical_lines(path) > PYTHON_SOURCE_MAX:
            violations.append(Violation(path, f"Python source exceeds {PYTHON_SOURCE_MAX} lines"))
    for path in (ROOT / "tests").rglob("*.py"):
        if physical_lines(path) > PYTHON_TEST_MAX:
            violations.append(Violation(path, f"Python test exceeds {PYTHON_TEST_MAX} lines"))
    for path in (PYTHON_ROOT / "engine" / "shell").glob("*.sh"):
        if physical_lines(path) > SHELL_SOURCE_MAX:
            violations.append(Violation(path, f"Engine shell module exceeds {SHELL_SOURCE_MAX} lines"))
    for path in ROOT.glob("*.sh"):
        if physical_lines(path) > SHELL_SOURCE_MAX:
            violations.append(Violation(path, f"Shell source exceeds {SHELL_SOURCE_MAX} lines"))
    for path in (ROOT / "scripts").glob("*.sh"):
        if physical_lines(path) > SHELL_SOURCE_MAX:
            violations.append(Violation(path, f"Shell source exceeds {SHELL_SOURCE_MAX} lines"))
    for path in UX_ROOT.rglob("*"):
        if path.suffix not in {".ts", ".tsx", ".css"} or "generated" in path.parts:
            continue
        if path.suffix == ".css":
            limit = CSS_MAX
        elif ".test." in path.name:
            limit = UX_TEST_MAX
        else:
            limit = UX_SOURCE_MAX
        if physical_lines(path) > limit:
            violations.append(Violation(path, f"Frontend source exceeds {limit} lines"))
    return violations


def node_span(node: ast.AST) -> int:
    start = getattr(node, "lineno", 0)
    end = getattr(node, "end_lineno", start)
    return max(0, end - start + 1)


def check_python_shapes() -> list[Violation]:
    violations: list[Violation] = []
    python_sources = list(PYTHON_ROOT.rglob("*.py")) + list((ROOT / "scripts").glob("*.py"))
    for path in python_sources:
        if "engine" in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                span = node_span(node)
                if span > PYTHON_FUNCTION_MAX:
                    violations.append(
                        Violation(path, f"Function {node.name!r} exceeds {PYTHON_FUNCTION_MAX} lines ({span})")
                    )
            if isinstance(node, ast.ClassDef):
                span = node_span(node)
                if span > PYTHON_CLASS_MAX:
                    violations.append(
                        Violation(path, f"Class {node.name!r} exceeds {PYTHON_CLASS_MAX} lines ({span})")
                    )
    return violations


def imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
    return modules


def check_backend_boundaries() -> list[Violation]:
    violations: list[Violation] = []
    forbidden = {
        "core": ("uv_fleet.api", "uv_fleet.services", "uv_fleet.runtime", "uv_fleet.integrations"),
        "integrations": ("uv_fleet.api", "uv_fleet.services", "uv_fleet.runtime"),
        "runtime": ("uv_fleet.api", "uv_fleet.services"),
        "services": ("uv_fleet.api",),
    }
    for layer, prefixes in forbidden.items():
        for path in (PYTHON_ROOT / layer).rglob("*.py"):
            for module in imported_modules(path):
                if module.startswith(prefixes):
                    violations.append(Violation(path, f"{layer} layer must not import {module}"))
    return violations


IMPORT_RE = re.compile(r"from\s+[\"'](@/[^\"']+)[\"']")


def check_frontend_boundaries() -> list[Violation]:
    violations: list[Violation] = []
    for path in UX_ROOT.rglob("*"):
        if path.suffix not in {".ts", ".tsx"} or "generated" in path.parts:
            continue
        imports = IMPORT_RE.findall(path.read_text(encoding="utf-8"))
        relative = path.relative_to(UX_ROOT)
        layer = relative.parts[0] if relative.parts else ""
        for module in imports:
            if layer == "components" and module.startswith(("@/features/", "@/pages/")):
                violations.append(Violation(path, f"shared component must not import {module}"))
            if layer == "api" and module.startswith(("@/features/", "@/pages/", "@/components/")):
                violations.append(Violation(path, f"API layer must not import UI module {module}"))
            if layer == "features" and module.startswith("@/pages/"):
                violations.append(Violation(path, f"feature must not import page {module}"))
    return violations



FORBIDDEN_BROWSER_APIS = (
    "sessionStorage",
    "indexedDB",
    "document.cookie",
    "cookieStore",
    "navigator.sendBeacon",
)
ABSOLUTE_URL_RE = re.compile(r"https?://", re.IGNORECASE)


def check_frontend_local_only() -> list[Violation]:
    violations: list[Violation] = []
    for path in UX_ROOT.rglob("*"):
        if path.suffix not in {".ts", ".tsx"} or "generated" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        relative = path.relative_to(UX_ROOT)
        for token in FORBIDDEN_BROWSER_APIS:
            if token in text:
                violations.append(Violation(path, f"unsupported browser persistence/telemetry token is forbidden: {token}"))
        if "localStorage" in text and (not relative.parts or relative.parts[0] != "preferences"):
            violations.append(Violation(path, "localStorage is allowed only through src/preferences for harmless local UI preferences"))
        if ABSOLUTE_URL_RE.search(text):
            violations.append(Violation(path, "frontend source must not contain external http/https URLs"))
        if path.relative_to(UX_ROOT).parts[0] != "api" and re.search(r"\bfetch\s*\(", text):
            violations.append(Violation(path, "frontend network calls must go through src/api"))
    return violations


def flattened_translation_keys(value: object, prefix: str = "") -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    flattened: dict[str, str] = {}
    for raw_key, raw_value in value.items():
        if not isinstance(raw_key, str):
            continue
        key = f"{prefix}.{raw_key}" if prefix else raw_key
        if isinstance(raw_value, dict):
            flattened.update(flattened_translation_keys(raw_value, key))
        elif isinstance(raw_value, str):
            flattened[key] = raw_value
    return flattened


def check_i18n_resources() -> list[Violation]:
    violations: list[Violation] = []
    locale_root = UX_ROOT / "i18n" / "locales"
    resources: dict[str, dict[str, str]] = {}
    for language in ("en", "sv"):
        path = locale_root / language / "translation.json"
        if not path.exists():
            violations.append(Violation(path, f"missing required {language} translation resource"))
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            violations.append(Violation(path, f"invalid translation JSON: {exc}"))
            continue
        resources[language] = flattened_translation_keys(payload)
        for key, text in resources[language].items():
            if not text.strip():
                violations.append(Violation(path, f"translation {key!r} must not be empty"))
    if "en" in resources and "sv" in resources:
        missing_sv = sorted(resources["en"].keys() - resources["sv"].keys())
        missing_en = sorted(resources["sv"].keys() - resources["en"].keys())
        for key in missing_sv:
            violations.append(Violation(locale_root / "sv" / "translation.json", f"missing key also present in English: {key}"))
        for key in missing_en:
            violations.append(Violation(locale_root / "en" / "translation.json", f"missing key also present in Swedish: {key}"))
    return violations


def check_runtime_persistence_boundary() -> list[Violation]:
    violations: list[Violation] = []
    allowed = {
        PYTHON_ROOT / "runtime" / "database.py",
        PYTHON_ROOT / "runtime" / "journal.py",
        PYTHON_ROOT / "runtime" / "state.py",
        PYTHON_ROOT / "runtime" / "execution.py",
        PYTHON_ROOT / "runtime" / "workflows.py",
        PYTHON_ROOT / "integrations" / "exclusions.py",
    }
    for path in PYTHON_ROOT.rglob("*.py"):
        if path in allowed or "engine" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        if "sqlite3" in text:
            violations.append(Violation(path, "SQLite access must stay inside the local persistence boundary"))
    return violations


def check_ssot_contract() -> list[Violation]:
    violations: list[Violation] = []
    discovery = PYTHON_ROOT / "services" / "discovery.py"
    discovery_text = discovery.read_text(encoding="utf-8")
    for forbidden in ("uv_fleet.integrations.git", "git status", "git branch"):
        if forbidden in discovery_text:
            violations.append(
                Violation(discovery, f"discovery must expose identity/scope only; forbidden readiness source: {forbidden}")
            )

    api_models = UX_ROOT / "api" / "models.ts"
    api_text = api_models.read_text(encoding="utf-8")
    if "@/api/generated/schema" not in api_text:
        violations.append(Violation(api_models, "frontend API types must come from generated OpenAPI schema"))
    if "export interface " in api_text:
        violations.append(Violation(api_models, "frontend API contracts must not be handwritten interfaces"))

    fleet_summary = UX_ROOT / "features" / "overview" / "components" / "FleetHealthSummary.tsx"
    summary_text = fleet_summary.read_text(encoding="utf-8")
    if ".filter(" in summary_text or ".reduce(" in summary_text:
        violations.append(
            Violation(fleet_summary, "fleet summary counts must come from backend FleetSnapshot, not be recomputed in React")
        )

    journal = PYTHON_ROOT / "runtime" / "journal.py"
    journal_text = journal.read_text(encoding="utf-8")
    if "class Journal" not in journal_text or "INSERT INTO journal_entries" not in journal_text:
        violations.append(Violation(journal, "operation/run history must use the canonical append-only SQLite journal"))

    fleet_service = PYTHON_ROOT / "services" / "fleet.py"
    fleet_text = fleet_service.read_text(encoding="utf-8")
    projection = PYTHON_ROOT / "core" / "projections" / "fleet.py"
    snapshot_text = projection.read_text(encoding="utf-8")
    if "_latest_run(latest_fleet_runs, OperationAction.UPDATE)" not in snapshot_text:
        violations.append(Violation(projection, "update summary must derive from retained generic latest-run operations"))
    if "readiness_from_init(" not in fleet_text or "state = self._state.read_view()" not in fleet_text or "journal = state.journal" not in fleet_text:
        violations.append(Violation(fleet_service, "Plan/Update gating must derive readiness from a pinned journal read view"))

    run_manager = PYTHON_ROOT / "services" / "run_manager.py"
    run_text = run_manager.read_text(encoding="utf-8")
    if "targets=targets" not in run_text:
        violations.append(Violation(run_manager, "fleet runs must execute their immutable captured target set"))

    api_client = UX_ROOT / "api" / "client.ts"
    client_text = api_client.read_text(encoding="utf-8")
    if '"/fleet/run"' in client_text:
        violations.append(Violation(api_client, "React must use canonical asynchronous /fleet/runs lifecycle API"))

    repository_table = UX_ROOT / "features" / "repositories" / "components" / "RepositoryTable.tsx"
    table_text = repository_table.read_text(encoding="utf-8")
    if "repo.readiness_state" not in table_text:
        violations.append(Violation(repository_table, "React readiness must come from FleetRepository.readiness_state"))
    return violations



def check_api_contract_ssot() -> list[Violation]:
    violations: list[Violation] = []
    openapi_path = ROOT / "ux" / "openapi.json"
    generated_path = UX_ROOT / "api" / "generated" / "schema.d.ts"
    generated_enums_path = UX_ROOT / "api" / "generated" / "enums.ts"
    try:
        from uv_fleet.api.app import create_app

        expected = json.dumps(create_app().openapi(), indent=2, sort_keys=True) + "\n"
        actual = openapi_path.read_text(encoding="utf-8")
        if actual != expected:
            violations.append(
                Violation(openapi_path, "committed OpenAPI schema is stale; run make api-schema")
            )
    except Exception as exc:  # architecture check should report contract failures clearly
        violations.append(Violation(openapi_path, f"could not validate OpenAPI contract: {exc}"))
        return violations

    try:
        from generate_api_types import render, render_enums

        openapi_payload = json.loads(openapi_path.read_text(encoding="utf-8"))
        expected_generated = render(openapi_payload)
        generated_text = generated_path.read_text(encoding="utf-8") if generated_path.exists() else ""
        if generated_text != expected_generated:
            violations.append(
                Violation(generated_path, "generated TypeScript API types are stale; run make api-types")
            )
        expected_enums = render_enums(openapi_payload)
        generated_enums_text = (
            generated_enums_path.read_text(encoding="utf-8") if generated_enums_path.exists() else ""
        )
        if generated_enums_text != expected_enums:
            violations.append(
                Violation(generated_enums_path, "generated runtime enums are stale; run make api-types")
            )
    except Exception as exc:
        violations.append(Violation(generated_path, f"could not validate generated API types: {exc}"))
    return violations



def check_frontend_state_vocabulary() -> list[Violation]:
    from uv_fleet.core.vocabulary import (
        ExecutionStatus,
        FleetRunEventType,
        FleetRunOutcome,
        FleetRunStatus,
        FleetScope,
        OperationAction,
        ReadinessState,
        ResultFreshness,
        SystemHealthStatus,
        ToolHealthReason,
        ToolStatus,
        Verdict,
    )
    from uv_fleet.core.models.explanation import ReasonCode

    vocabularies = (
        ExecutionStatus,
        FleetRunEventType,
        FleetRunOutcome,
        FleetRunStatus,
        FleetScope,
        OperationAction,
        ReadinessState,
        ReasonCode,
        ResultFreshness,
        SystemHealthStatus,
        ToolHealthReason,
        ToolStatus,
        Verdict,
    )
    values = {str(member.value) for vocabulary in vocabularies for member in vocabulary}
    quoted = re.compile(r'(["\'])([^"\']+)\1')
    violations: list[Violation] = []
    for path in UX_ROOT.rglob("*"):
        if path.suffix not in {".ts", ".tsx"}:
            continue
        if "generated" in path.parts or "i18n" in path.parts or path.name.endswith((".test.ts", ".test.tsx")):
            continue
        for match in quoted.finditer(path.read_text(encoding="utf-8")):
            if match.group(2) in values:
                violations.append(
                    Violation(
                        path,
                        f"raw machine-state literal {match.group(2)!r} is forbidden; import it from api/generated/enums",
                    )
                )
    return violations




def _config_value(text: str, key: str, indent: int = 2) -> str | None:
    match = re.search(
        rf"^\s{{{indent}}}{re.escape(key)}:\s*(.*?)\s*$",
        text,
        re.MULTILINE,
    )
    return match.group(1).strip().strip("\"'") if match is not None else None


def _check_engine_policy_defaults(
    mani_path: Path,
    shell_path: Path,
    defaults: dict[str, str],
) -> list[Violation]:
    violations: list[Violation] = []
    mani_text = mani_path.read_text(encoding="utf-8")
    shell_text = shell_path.read_text(encoding="utf-8") + "\n" + "\n".join(
        path.read_text(encoding="utf-8") for path in sorted((shell_path.parent / "shell").glob("*.sh"))
    )
    for key, expected in defaults.items():
        if _config_value(mani_text, key) != expected:
            violations.append(Violation(mani_path, f"{key} must match core policy {expected!r}"))
        shell_match = re.search(
            rf'^' + re.escape(key) + r'="\$\{' + re.escape(key) + r':-([^}]*)\}"$',
            shell_text,
            re.MULTILINE,
        )
        if shell_match is None or shell_match.group(1) != expected:
            violations.append(Violation(shell_path, f"{key} fallback must match core policy {expected!r}"))
    return violations


def _check_compatibility_policy_copies(
    mani_path: Path,
    shell_path: Path,
    schema_version: int,
    exclusion_reason: str,
    parallelism: int,
) -> list[Violation]:
    violations: list[Violation] = []
    mani_text = mani_path.read_text(encoding="utf-8")
    shell_text = shell_path.read_text(encoding="utf-8") + "\n" + "\n".join(
        path.read_text(encoding="utf-8") for path in sorted((shell_path.parent / "shell").glob("*.sh"))
    )
    schema_versions = {int(v) for v in re.findall(r'"schema_version":\s*([0-9]+)', shell_text)}
    if schema_versions != {schema_version}:
        violations.append(Violation(shell_path, f"all report schemas must be {schema_version}"))
    exclusions_path = PYTHON_ROOT / "integrations" / "exclusions.py"
    exclusions_text = exclusions_path.read_text(encoding="utf-8")
    reason_match = re.search(r'^DEFAULT_REASON = ["\'](.*?)["\']$', exclusions_text, re.MULTILINE)
    if reason_match is None or reason_match.group(1) != exclusion_reason:
        violations.append(Violation(exclusions_path, "default exclusion reason drifted from core policy"))
    if _config_value(mani_text, "exclusion_reason", indent=6) != exclusion_reason:
        violations.append(Violation(mani_path, "mani exclusion reason drifted from core policy"))
    forks = {int(value) for value in re.findall(r'^\s+forks:\s*([0-9]+)\s*$', mani_text, re.MULTILINE)}
    if forks and forks != {parallelism}:
        violations.append(Violation(mani_path, f"mani parallel forks must be {parallelism}"))
    return violations


def check_state_vocabulary_artifact() -> list[Violation]:
    path = PYTHON_ROOT / "engine" / "generated" / "state-vocabulary.json"
    try:
        from export_state_vocabulary import render

        expected = render()
        actual = path.read_text(encoding="utf-8") if path.exists() else ""
        if actual != expected:
            return [Violation(path, "canonical state vocabulary is stale; regenerate it")]
    except Exception as exc:
        return [Violation(path, f"could not validate state vocabulary: {exc}")]
    return []


def check_policy_default_consistency() -> list[Violation]:
    from uv_fleet.core.policy import (
        DEFAULT_ENGINE_ENV,
        DEFAULT_EXCLUSION_REASON,
        DEFAULT_FLEET_PARALLELISM,
        OPERATION_SCHEMA_VERSION,
    )

    mani_path = ROOT / "mani" / "uv-fleet-updater.yaml"
    shell_path = PYTHON_ROOT / "engine" / "uv-fleet-updater.sh"
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    required_uv = project.get("tool", {}).get("uv", {}).get("required-version")
    expected_required = f">={DEFAULT_ENGINE_ENV['UV_FLEET_MIN_UV_VERSION']}"
    violations: list[Violation] = []
    if required_uv != expected_required:
        violations.append(Violation(ROOT / "pyproject.toml", f"tool.uv.required-version must be {expected_required!r}"))
    violations.extend(_check_engine_policy_defaults(mani_path, shell_path, DEFAULT_ENGINE_ENV))
    violations.extend(
        _check_compatibility_policy_copies(
            mani_path,
            shell_path,
            OPERATION_SCHEMA_VERSION,
            DEFAULT_EXCLUSION_REASON,
            DEFAULT_FLEET_PARALLELISM,
        )
    )
    return violations


def check_release_version_consistency() -> list[Violation]:
    from uv_fleet import __version__

    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    project_version = project["project"]["version"]
    version_file = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    versions = {
        "package": __version__,
        "pyproject": project_version,
        "VERSION": version_file,
    }
    if len(set(versions.values())) == 1:
        return []
    rendered = ", ".join(f"{name}={value}" for name, value in versions.items())
    return [Violation(ROOT / "VERSION", f"release version drift detected: {rendered}")]

def main() -> int:
    checks = (
        check_file_sizes,
        check_python_shapes,
        check_backend_boundaries,
        check_frontend_boundaries,
        check_frontend_local_only,
        check_runtime_persistence_boundary,
        check_i18n_resources,
        check_ssot_contract,
        check_api_contract_ssot,
        check_frontend_state_vocabulary,
        check_typed_state_contract,
        check_provenance_contract,
        check_policy_provenance_contract,
        check_explanation_ssot_contract,
        check_run_lineage_contract,
        check_journal_contract,
        check_history_contract,
        check_junior_ux_contract,
        check_product_workflow_contract,
        check_capability_registry_contract,
        check_contributor_contract,
        check_automation_campaign_contract,
        check_sqlite_persistence_contract,
        check_execution_contract,
        check_snapshot_projection_contract,
        check_state_vocabulary_artifact,
        check_policy_default_consistency,
        check_release_version_consistency,
    )
    violations = [violation for check in checks for violation in check()]
    if not violations:
        print("Architecture checks passed")
        return 0
    print("Architecture checks failed:", file=sys.stderr)
    for violation in violations:
        path = violation.path.relative_to(ROOT)
        print(f"  {path}: {violation.message}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
