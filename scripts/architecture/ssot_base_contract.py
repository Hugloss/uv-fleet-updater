from __future__ import annotations

import json

from architecture.common import PYTHON_ROOT, ROOT, UX_ROOT, Violation


def check_runtime_persistence_boundary() -> list[Violation]:
    violations: list[Violation] = []
    allowed = {
        PYTHON_ROOT / "runtime" / "database.py",
        PYTHON_ROOT / "runtime" / "journal.py",
        PYTHON_ROOT / "runtime" / "state.py",
        PYTHON_ROOT / "runtime" / "workflow_definitions.py",
        PYTHON_ROOT / "runtime" / "workflow_executions.py",
        PYTHON_ROOT / "runtime" / "direct_attempts.py",
        PYTHON_ROOT / "runtime" / "direct_attempt_records.py",
        PYTHON_ROOT / "runtime" / "journal_store.py",
        PYTHON_ROOT / "runtime" / "exclusions.py",
        PYTHON_ROOT / "runtime" / "state_revision.py",
        PYTHON_ROOT / "runtime" / "execution" / "sqlite_lease.py",
    }
    for path in PYTHON_ROOT.rglob("*.py"):
        if path in allowed or "engine" in path.parts:
            continue
        if "sqlite3" in path.read_text(encoding="utf-8"):
            violations.append(Violation(path, "SQLite access must stay inside the local persistence boundary"))
    return violations


def check_ssot_contract() -> list[Violation]:
    violations: list[Violation] = []
    discovery = PYTHON_ROOT / "services" / "discovery.py"
    discovery_text = discovery.read_text(encoding="utf-8")
    for forbidden in ("uv_fleet.integrations.git", "git status", "git branch"):
        if forbidden in discovery_text:
            violations.append(Violation(discovery, f"discovery must expose identity/scope only; forbidden readiness source: {forbidden}"))

    api_models = UX_ROOT / "domain" / "api" / "models.ts"
    api_text = api_models.read_text(encoding="utf-8")
    if "@/domain/api/generated/schema" not in api_text:
        violations.append(Violation(api_models, "frontend API types must come from generated OpenAPI schema"))
    if "export interface " in api_text:
        violations.append(Violation(api_models, "frontend API contracts must not be handwritten interfaces"))

    fleet_summary = UX_ROOT / "features" / "overview" / "components" / "FleetHealthSummary.tsx"
    summary_text = fleet_summary.read_text(encoding="utf-8")
    if ".filter(" in summary_text or ".reduce(" in summary_text:
        violations.append(Violation(fleet_summary, "fleet summary counts must come from backend FleetSnapshot, not be recomputed in React"))

    journal = PYTHON_ROOT / "runtime" / "journal.py"
    journal_store = PYTHON_ROOT / "runtime" / "journal_store.py"
    journal_text = journal.read_text(encoding="utf-8") + journal_store.read_text(encoding="utf-8")
    if "class Journal" not in journal_text or "INSERT INTO journal_entries" not in journal_text:
        violations.append(Violation(journal, "operation/run history must use the canonical append-only SQLite journal"))

    projection = PYTHON_ROOT / "core" / "projections" / "fleet.py"
    if "context.latest_run(OperationAction.UPDATE)" not in projection.read_text(encoding="utf-8"):
        violations.append(Violation(projection, "update summary must derive from retained generic latest-run operations"))
    admission = PYTHON_ROOT / "services" / "capability_admission.py"
    admission_text = admission.read_text(encoding="utf-8")
    if "readiness_from_init(" not in admission_text or "state.journal.current(" not in admission_text:
        violations.append(Violation(admission, "Plan/Update gating must derive readiness from a pinned journal read view"))

    run_manager = PYTHON_ROOT / "services" / "run_manager.py"
    if "lambda: self._run_execution.execute(fleet_run_id, action, target, targets, ticket)" not in run_manager.read_text(encoding="utf-8"):
        violations.append(Violation(run_manager, "fleet runs must execute their immutable captured target set"))

    api_client = UX_ROOT / "app" / "createApiClient.ts"
    if '"/fleet/run"' in api_client.read_text(encoding="utf-8"):
        violations.append(Violation(api_client, "React must use canonical asynchronous /fleet/runs lifecycle API"))

    repository_table = UX_ROOT / "features" / "repositories" / "components" / "RepositoryTable.tsx"
    if "repo.readiness_state" not in repository_table.read_text(encoding="utf-8"):
        violations.append(Violation(repository_table, "React readiness must come from FleetRepository.readiness_state"))
    return violations


def check_api_contract_ssot() -> list[Violation]:
    violations: list[Violation] = []
    openapi_path = ROOT / "ux" / "openapi.json"
    generated_path = UX_ROOT / "domain" / "api" / "generated" / "schema.d.ts"
    generated_enums_path = UX_ROOT / "domain" / "api" / "generated" / "enums.ts"
    try:
        from uv_fleet.api.app import create_app

        expected = json.dumps(create_app().openapi(), indent=2, sort_keys=True) + "\n"
        if openapi_path.read_text(encoding="utf-8") != expected:
            violations.append(Violation(openapi_path, "committed OpenAPI schema is stale; run make api-schema"))
    except Exception as exc:
        violations.append(Violation(openapi_path, f"could not validate OpenAPI contract: {exc}"))
        return violations

    try:
        from generate_api_types import render, render_enums

        openapi_payload = json.loads(openapi_path.read_text(encoding="utf-8"))
        expected_generated = render(openapi_payload)
        generated_text = generated_path.read_text(encoding="utf-8") if generated_path.exists() else ""
        if generated_text != expected_generated:
            violations.append(Violation(generated_path, "generated TypeScript API types are stale; run make api-types"))
        expected_enums = render_enums(openapi_payload)
        generated_enums_text = generated_enums_path.read_text(encoding="utf-8") if generated_enums_path.exists() else ""
        if generated_enums_text != expected_enums:
            violations.append(Violation(generated_enums_path, "generated runtime enums are stale; run make api-types"))
    except Exception as exc:
        violations.append(Violation(generated_path, f"could not validate generated API types: {exc}"))
    return violations
