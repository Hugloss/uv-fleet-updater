from __future__ import annotations

from architecture.common import PYTHON_ROOT, UX_ROOT, Violation


def check_product_workflow_contract() -> list[Violation]:
    """Keep attention, campaigns, and review preparation as projections over canonical facts."""
    violations: list[Violation] = []

    database = PYTHON_ROOT / "runtime" / "database.py"
    database_text = database.read_text(encoding="utf-8")
    for forbidden in ("attention_items", "issues", "campaigns", "review_preparations"):
        if f"CREATE TABLE {forbidden}" in database_text or f"CREATE TABLE IF NOT EXISTS {forbidden}" in database_text:
            violations.append(
                Violation(database, "attention/campaign/review state must project from scope + journal facts, not a second table")
            )

    for forbidden in ("recipe_results", "security_findings", "sbom_documents", "migration_candidates"):
        if f"CREATE TABLE {forbidden}" in database_text or f"CREATE TABLE IF NOT EXISTS {forbidden}" in database_text:
            violations.append(Violation(database, "commands/security/migration must project from journal + filesystem facts, not shadow tables"))

    enums = PYTHON_ROOT / "core" / "vocabulary" / "operation.py"
    enum_text = enums.read_text(encoding="utf-8")
    if "PREPARE_REVIEW = \"prepare-review\"" not in enum_text:
        violations.append(Violation(enums, "canonical prepare-review action vocabulary is missing"))
    for forbidden in ("def fleet_supported(", "def parallel_safe(", "def accepts_dependency_target(", "def requires_ready_init("):
        if forbidden in enum_text:
            violations.append(Violation(enums, "operation execution semantics must live in the capability registry, not OperationAction"))

    operation = PYTHON_ROOT / "core" / "models" / "operation.py"
    if "target: OperationTarget | None" not in operation.read_text(encoding="utf-8"):
        violations.append(Violation(operation, "OperationReport must retain the canonical typed operation target"))

    run = PYTHON_ROOT / "core" / "models" / "run.py"
    run_text = run.read_text(encoding="utf-8")
    if "target: OperationTarget | None" not in run_text or "report.target != self.run.target" not in run_text:
        violations.append(Violation(run, "fleet-run intent and operation target lineage must stay unified"))

    projection_files = {
        "def build_fleet_attention(": PYTHON_ROOT / "core" / "projections" / "attention.py",
        "def build_review_preparation(": PYTHON_ROOT / "core" / "projections" / "review.py",
    }
    for token, projections in projection_files.items():
        if token not in projections.read_text(encoding="utf-8"):
            violations.append(Violation(projections, f"product read projection missing {token!r}"))

    campaign_service = PYTHON_ROOT / "services" / "dependencies.py"
    campaign_text = campaign_service.read_text(encoding="utf-8")
    if "view = self._state.read_view()" not in campaign_text or "view.journal.current(" not in campaign_text:
        violations.append(Violation(campaign_service, "campaign preview must derive from one pinned local-state read view"))

    fleet = PYTHON_ROOT / "services" / "fleet.py"
    fleet_text = fleet.read_text(encoding="utf-8")
    for token in ("capability_for(action, target)", "FleetCapabilityAdmission"):
        if token not in fleet_text:
            violations.append(Violation(fleet, "fleet admission must be driven by canonical capability policy"))

    routes = PYTHON_ROOT / "api" / "routes" / "fleet.py"
    route_text = routes.read_text(encoding="utf-8")
    if '/campaigns/dependency/{package}' not in route_text:
        violations.append(Violation(routes, "dependency campaign preview must be exposed by the fleet API"))
    if "target=request.target" not in route_text or "repository_ids=" not in route_text:
        violations.append(Violation(routes, "targeted campaigns must reuse the canonical fleet-run admission endpoint"))

    client = UX_ROOT / "app" / "createApiClient.ts"
    client_text = client.read_text(encoding="utf-8")
    if "dependencyCampaign" not in client_text or "target: options?.target" not in client_text:
        violations.append(Violation(client, "browser campaigns must use canonical campaign/fleet APIs"))

    actions = UX_ROOT / "features" / "maintenance" / "components" / "GuidedMaintenance.tsx"
    action_text = actions.read_text(encoding="utf-8")
    if "reviewPreparation" not in action_text:
        violations.append(Violation(actions, "review preparation availability must come from the backend projection"))
    if ".filter((report) => report.repository_verdict" in action_text:
        violations.append(Violation(actions, "React must not re-derive review readiness from Update reports"))

    attention = UX_ROOT / "features" / "attention" / "components" / "AttentionCenter.tsx"
    campaign = UX_ROOT / "features" / "campaigns" / "components" / "DependencyCampaign.tsx"
    if not attention.exists():
        violations.append(Violation(attention, "browser must expose the current attention/resolution center"))
    if not campaign.exists():
        violations.append(Violation(campaign, "browser must expose targeted dependency campaigns"))

    command_service = PYTHON_ROOT / "services" / "command_center.py"
    security_service = PYTHON_ROOT / "services" / "security.py"
    migration_service = PYTHON_ROOT / "services" / "migration.py"
    capability_executor = PYTHON_ROOT / "services" / "capability_executor.py"
    for path, token, message in (
        (command_service, "journal.current(", "fleet recipes must project from target-aware journal facts"),
        (security_service, "journal.current(", "security aggregation must project from UV audit journal facts"),
        (migration_service, "preview_from(self, state: LocalStateReadView)", "migration preview must use a pinned durable state cut"),
        (capability_executor, "capability_for(request.action, request.target)", "capability execution must resolve through the capability registry"),
        (capability_executor, "self._adapters.resolve(capability)", "capability execution must dispatch through the typed adapter resolver"),
        (capability_executor, "self._commit.commit(session, result.report)", "CapabilityExecutor must use the guarded canonical operation commit boundary"),
    ):
        if token not in path.read_text(encoding="utf-8"):
            violations.append(Violation(path, message))

    return violations
