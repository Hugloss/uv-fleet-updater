from __future__ import annotations

from architecture.common import PYTHON_ROOT, UX_ROOT, Violation


def check_automation_campaign_contract() -> list[Violation]:
    """Keep workflows and fleet campaigns on canonical capability/run/state boundaries."""
    violations: list[Violation] = []

    database = PYTHON_ROOT / "runtime" / "database.py"
    database_text = database.read_text(encoding="utf-8")
    for required in (
        "CREATE TABLE IF NOT EXISTS workflow_definitions",
        "CREATE TABLE IF NOT EXISTS workflow_executions",
        "workflow_one_active_execution",
    ):
        if required not in database_text:
            violations.append(Violation(database, f"durable workflow storage missing {required!r}"))
    for forbidden in ("workflow_issues", "workflow_health_history", "python_campaigns", "dependency_group_campaigns"):
        if f"CREATE TABLE IF NOT EXISTS {forbidden}" in database_text:
            violations.append(Violation(database, "workflow health and campaigns must remain projections, not shadow tables"))

    workflow_model = PYTHON_ROOT / "core" / "models" / "workflow.py"
    workflow_model_text = workflow_model.read_text(encoding="utf-8")
    if "capability_for(" in workflow_model_text or "resolve_capability_intent(" in workflow_model_text:
        violations.append(Violation(workflow_model, "workflow Pydantic models must not depend on global capability composition"))

    workflow_service = PYTHON_ROOT / "services" / "workflows.py"
    workflow_service_text = workflow_service.read_text(encoding="utf-8")
    for token in (
        "resolve_capability_intent(step.action, step.target)",
        "CommandSafety.READ_ONLY",
        "Watch mode only schedules read-only capabilities",
    ):
        if token not in workflow_service_text:
            violations.append(Violation(workflow_service, f"workflow capability/safety contract missing {token!r}"))
    workflow_execution = PYTHON_ROOT / "services" / "workflow_execution.py"
    workflow_text = workflow_service.read_text(encoding="utf-8") + workflow_execution.read_text(encoding="utf-8")
    if "self._runs.start(" not in workflow_text:
        violations.append(Violation(workflow_execution, "saved workflows must execute through FleetRunManager"))
    for forbidden in ("subprocess", "run_command(", "os.system", "shell=True"):
        if forbidden in workflow_text:
            violations.append(Violation(workflow_service, "workflow scheduler must not execute commands outside fleet runs"))

    target = PYTHON_ROOT / "core" / "models" / "target.py"
    target_text = target.read_text(encoding="utf-8")
    for token in ("class PythonTarget", "class DependencyGroupTarget"):
        if token not in target_text:
            violations.append(Violation(target, f"typed campaign intent missing {token!r}"))

    capabilities = PYTHON_ROOT / "core" / "capability_campaign_definitions.py"
    capability_text = capabilities.read_text(encoding="utf-8")
    for token in (
        '"python-plan"',
        '"python-update"',
        '"group-plan"',
        '"group-update"',
        "CapabilityRunnerKind.CAMPAIGN",
        "CapabilityPrerequisite.CURRENT_PLAN",
    ):
        if token not in capability_text:
            violations.append(Violation(capabilities, f"campaign capability registry missing {token!r}"))

    campaign_runner = PYTHON_ROOT / "integrations" / "campaigns.py"
    campaign_runner_text = campaign_runner.read_text(encoding="utf-8")
    focused_campaigns = (
        PYTHON_ROOT / "integrations" / "python_campaign.py",
        PYTHON_ROOT / "integrations" / "dependency_group_campaign.py",
        PYTHON_ROOT / "integrations" / "review_preparation.py",
        PYTHON_ROOT / "integrations" / "campaign_reporting.py",
    )
    campaign_implementation_text = "\n".join(path.read_text(encoding="utf-8") for path in focused_campaigns)
    for token in (
        '"--upgrade-group"',
        '"python", "pin"',
        '"--python"',
        "OperationReport(",
    ):
        if token not in campaign_implementation_text:
            violations.append(Violation(campaign_runner, f"focused UV-native campaign implementation missing {token!r}"))
    if len(campaign_runner_text.splitlines()) > 90:
        violations.append(Violation(campaign_runner, "CampaignRunner must remain a thin dispatcher across focused campaign owners"))

    campaign_service = PYTHON_ROOT / "services" / "campaigns.py"
    campaign_service_text = campaign_service.read_text(encoding="utf-8")
    if campaign_service_text.count("self._state.read_view()") < 2:
        violations.append(Violation(campaign_service, "each campaign preview must derive from one pinned local-state read view"))

    fleet = PYTHON_ROOT / "services" / "fleet.py"
    fleet_text = fleet.read_text(encoding="utf-8")
    for forbidden in (
        "if action is OperationAction.PLAN",
        "if action is OperationAction.UPDATE",
        "if isinstance(target, PythonTarget) and action",
        "if isinstance(target, DependencyGroupTarget) and action",
    ):
        if forbidden in fleet_text:
            violations.append(Violation(fleet, "campaign admission must stay capability-driven, not action/target switch-driven"))

    workflow_ui = UX_ROOT / "features" / "workflows" / "components" / "WorkflowCenter.tsx"
    workflow_ui_text = workflow_ui.read_text(encoding="utf-8")
    for token in ("CommandSafety.READ_ONLY", "WorkflowHealthChange.NEW_ISSUES", "WorkflowHealthChange.RESOLVED"):
        if token not in workflow_ui_text:
            violations.append(Violation(workflow_ui, f"watch-mode UX contract missing {token!r}"))

    settings_ui = UX_ROOT / "app" / "pages" / "SettingsPage.tsx"
    if "Notification.requestPermission" not in settings_ui.read_text(encoding="utf-8"):
        violations.append(Violation(settings_ui, "browser notification permission must be owned by Settings"))

    return violations
