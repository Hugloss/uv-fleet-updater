from __future__ import annotations

from architecture.common import ROOT, UX_ROOT, Violation


def check_junior_ux_contract() -> list[Violation]:
    """Keep the default GUI task-oriented and progressively disclose specialist tooling."""
    violations: list[Violation] = []

    overview = UX_ROOT / "app" / "pages" / "OverviewPage.tsx"
    if overview.exists():
        violations.append(Violation(overview, "the monolithic OverviewPage must not return; use task-focused pages"))

    app = UX_ROOT / "app" / "App.tsx"
    app_text = app.read_text(encoding="utf-8")
    for required in ("FleetPage", "HistoryPage", "ToolsPage", "SettingsPage", "HelpPage", "AppShell"):
        if required not in app_text:
            violations.append(Violation(app, f"app shell must expose task-focused page {required!r}"))

    fleet = UX_ROOT / "app" / "pages" / "FleetPage.tsx"
    fleet_text = fleet.read_text(encoding="utf-8")
    for forbidden in (
        "FleetCommandCenter",
        "DependencyCampaign",
        "DependencyGroupCampaign",
        "PythonCampaign",
        "SecurityCenter",
        "AdoptUv",
        "WorkflowCenter",
        "SnapshotProvenance",
        "SystemHealthPanel",
        "RunHistory",
        "FleetActions",
    ):
        if forbidden in fleet_text:
            violations.append(Violation(fleet, f"default Fleet page must not embed advanced/history surface {forbidden!r}"))
    for required in ("GuidedMaintenance", "RepositoryTable", "selectedIds", "CurrentRunPanel"):
        if required not in fleet_text:
            violations.append(Violation(fleet, f"junior Fleet workflow missing {required!r}"))

    maintenance = UX_ROOT / "features" / "maintenance" / "components" / "GuidedMaintenance.tsx"
    maintenance_text = maintenance.read_text(encoding="utf-8")
    if "OperationAction.VERIFY" in maintenance_text:
        violations.append(Violation(maintenance, "manual Verify must not be a primary guided-maintenance step"))
    for required in ("OperationAction.INIT", "OperationAction.PLAN", "OperationAction.UPDATE", "OperationAction.PREPARE_REVIEW"):
        if required not in maintenance_text:
            violations.append(Violation(maintenance, f"guided maintenance missing canonical action {required!r}"))

    settings = UX_ROOT / "app" / "pages" / "SettingsPage.tsx"
    settings_text = settings.read_text(encoding="utf-8")
    for required in ("ExperienceMode", "SnapshotProvenance", "SystemHealthPanel", "PrivacyNotice", "advancedOpen"):
        if required not in settings_text:
            violations.append(Violation(settings, f"Settings progressive-disclosure contract missing {required!r}"))

    preferences = UX_ROOT / "app" / "preferences.ts"
    preference_text = preferences.read_text(encoding="utf-8")
    if 'return window.localStorage.getItem(EXPERIENCE_KEY) === "advanced" ? "advanced" : "standard"' not in preference_text:
        violations.append(Violation(preferences, "Standard experience must remain the default"))

    tools = UX_ROOT / "app" / "pages" / "ToolsPage.tsx"
    tools_text = tools.read_text(encoding="utf-8")
    for required in ("STANDARD_TOOLS", "ADVANCED_TOOLS", 'experience === "advanced"'):
        if required not in tools_text:
            violations.append(Violation(tools, f"Tools progressive-disclosure contract missing {required!r}"))

    result_card = UX_ROOT / "features" / "history" / "components" / "OperationResultCard.tsx"
    if "technicalDetails" not in result_card.read_text(encoding="utf-8") or "<details" not in result_card.read_text(encoding="utf-8"):
        violations.append(Violation(result_card, "technical result evidence must remain collapsed behind details"))

    quickstart = ROOT / "docs" / "QUICKSTART.md"
    quickstart_text = quickstart.read_text(encoding="utf-8")
    for required in ("make setup", "make dev", "http://127.0.0.1:5173", "Check fleet", "Prepare review"):
        if required not in quickstart_text:
            violations.append(Violation(quickstart, f"GUI quickstart missing required first-day instruction {required!r}"))
    if "never commits" in quickstart_text.lower():
        violations.append(Violation(quickstart, "quickstart must not claim UV Fleet never creates local commits"))

    return violations
