from __future__ import annotations

from architecture.common import PYTHON_ROOT, ROOT, UX_ROOT, Violation


def check_history_contract() -> list[Violation]:
    """Keep durable history as a projection of the canonical append-only journal."""
    violations: list[Violation] = []

    database = PYTHON_ROOT / "runtime" / "database.py"
    database_text = database.read_text(encoding="utf-8")
    for forbidden in ("run_history", "operation_history", "fleet_history"):
        if f"CREATE TABLE {forbidden}" in database_text or f"CREATE TABLE IF NOT EXISTS {forbidden}" in database_text:
            violations.append(
                Violation(database, "run/operation history must project from journal_entries, not a second history table")
            )

    view = PYTHON_ROOT / "runtime" / "journal_view.py"
    view_text = view.read_text(encoding="utf-8")
    if "def run_history(" not in view_text or "queued_run_revisions(self._entries)" not in view_text:
        violations.append(Violation(view, "fleet run history must derive from the pinned JournalReadView"))

    models = PYTHON_ROOT / "core" / "models" / "run.py"
    model_text = models.read_text(encoding="utf-8")
    history_block = model_text.split("class FleetRunHistoryItem", 1)[-1].split("class FleetRunHistoryPage", 1)[0]
    if "operations:" in history_block:
        violations.append(Violation(models, "paged run history must stay compact and must not embed OperationReport lists"))
    if "return fleet_run_outcome(self.run)" not in history_block:
        violations.append(Violation(models, "history outcome must use the canonical fleet_run_outcome projection"))

    routes = PYTHON_ROOT / "api" / "routes" / "fleet.py"
    route_text = routes.read_text(encoding="utf-8")
    if '@router.get("/runs", response_model=FleetRunHistoryPage)' not in route_text:
        violations.append(Violation(routes, "fleet history must be exposed through GET /api/fleet/runs"))
    if '@router.get("/runs/{fleet_run_id}", response_model=FleetRunDetail)' not in route_text:
        violations.append(Violation(routes, "full run details must stay behind the canonical run-detail endpoint"))

    client = UX_ROOT / "app" / "createApiClient.ts"
    client_text = client.read_text(encoding="utf-8")
    if "fleetRunHistory" not in client_text or "fleetRunDetail" not in client_text:
        violations.append(Violation(client, "browser history must use canonical fleet history/detail API calls"))

    history_component = UX_ROOT / "features" / "history" / "components" / "RunHistory.tsx"
    if not history_component.exists():
        violations.append(Violation(history_component, "browser must expose durable fleet run history"))

    return violations
