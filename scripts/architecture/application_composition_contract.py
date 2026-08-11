from __future__ import annotations

from architecture.common import PYTHON_ROOT, Violation


def check_application_composition_contract() -> list[Violation]:
    violations: list[Violation] = []
    application = PYTHON_ROOT / "application.py"
    dependencies = PYTHON_ROOT / "api" / "dependencies.py"
    api_app = PYTHON_ROOT / "api" / "app.py"
    scheduler = PYTHON_ROOT / "runtime" / "workflow_scheduler.py"
    workflows = PYTHON_ROOT / "services" / "workflows.py"
    run_model = PYTHON_ROOT / "core" / "models" / "run.py"

    application_text = application.read_text(encoding="utf-8")
    for token in ("class ApplicationRuntime", "def build(cls)", "def _build_runtime_foundation(", "def _build_product_services(", "def start_background(", "def shutdown("):
        if token not in application_text:
            violations.append(Violation(application, f"explicit process composition root missing {token!r}"))

    for forbidden in ("ServiceLocator", "DependencyContainer", "service_registry", "services: dict"):
        if forbidden in application_text:
            violations.append(Violation(application, f"composition must remain statically explicit; forbidden service-locator pattern: {forbidden!r}"))

    deps_text = dependencies.read_text(encoding="utf-8")
    if "return ApplicationRuntime.build()" not in deps_text:
        violations.append(Violation(dependencies, "FastAPI dependencies must resolve from ApplicationRuntime"))
    for forbidden in ("LocalDatabase(", "LocalState(", "ExecutionCoordinator(", "FleetRunManager("):
        if forbidden in deps_text:
            violations.append(Violation(dependencies, f"API dependencies must not hand-wire runtime services: {forbidden!r}"))

    api_text = api_app.read_text(encoding="utf-8")
    for token in ("runtime.start_background()", "runtime.shutdown(wait_for_runs=False)"):
        if token not in api_text:
            violations.append(Violation(api_app, f"API lifespan must own runtime lifecycle: {token!r}"))

    scheduler_text = scheduler.read_text(encoding="utf-8")
    for token in ("class WorkflowScheduler", "class WorkflowSchedulerSnapshot", "daemon=False", "thread.join(", "failures=", "last_failure="):
        if token not in scheduler_text:
            violations.append(Violation(scheduler, f"managed workflow scheduler lifecycle missing {token!r}"))
    workflow_text = workflows.read_text(encoding="utf-8")
    for forbidden in ("Thread(", "daemon="):
        if forbidden in workflow_text:
            violations.append(Violation(workflows, f"WorkflowService must not own process worker lifecycle: {forbidden!r}"))

    run_text = run_model.read_text(encoding="utf-8")
    for token in ("class FleetRunFailure", "code: str", "kind: ErrorKind", "retryable: bool", "stage: FleetRunFailureStage"):
        if token not in run_text:
            violations.append(Violation(run_model, f"durable structured run failure contract missing {token!r}"))
    return violations
