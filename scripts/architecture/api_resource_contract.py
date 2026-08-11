from __future__ import annotations

from architecture.common import PYTHON_ROOT, Violation


def check_api_resource_ownership_contract() -> list[Violation]:
    violations: list[Violation] = []
    routes = PYTHON_ROOT / "api" / "routes"
    app = PYTHON_ROOT / "api" / "app.py"
    broad_fleet = routes / "fleet.py"
    if broad_fleet.exists():
        violations.append(
            Violation(
                broad_fleet,
                "Fleet HTTP resources must stay in focused route owners; do not restore the broad fleet.py aggregator",
            )
        )

    expected = {
        "fleet_snapshot.py": ('APIRouter(prefix="/fleet"', '@router.get(""'),
        "fleet_campaigns.py": ('APIRouter(prefix="/fleet/campaigns"', '/dependency/{package}', '/python/{version}', '/group/{group}'),
        "fleet_command_center.py": ('APIRouter(prefix="/fleet"', '/recipes'),
        "fleet_security.py": ('APIRouter(prefix="/fleet/security"', '/sbom/{fleet_run_id}'),
        "fleet_migration.py": ('APIRouter(prefix="/fleet"', '/adopt-uv'),
        "fleet_runs.py": ('APIRouter(prefix="/fleet/runs"', '@router.post(""', '/{fleet_run_id}/cancel', '/{fleet_run_id}/events'),
    }
    for name, markers in expected.items():
        path = routes / name
        if not path.exists():
            violations.append(Violation(path, f"missing focused Fleet API resource owner {name}"))
            continue
        text = path.read_text(encoding="utf-8")
        for marker in markers:
            if marker not in text:
                violations.append(Violation(path, f"Fleet API resource owner missing {marker!r}"))

    app_text = app.read_text(encoding="utf-8")
    for module in (
        "fleet_snapshot",
        "fleet_campaigns",
        "fleet_command_center",
        "fleet_security",
        "fleet_migration",
        "fleet_runs",
    ):
        if f"app.include_router({module}.router" not in app_text:
            violations.append(Violation(app, f"application must include focused Fleet API router {module!r}"))
    return violations
