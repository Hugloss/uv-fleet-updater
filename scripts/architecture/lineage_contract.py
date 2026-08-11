from __future__ import annotations

import inspect

from architecture.common import PYTHON_ROOT, Violation


def check_run_lineage_contract() -> list[Violation]:
    from uv_fleet.core.models.run import FleetRunEvent
    from uv_fleet.runtime.journal import Journal

    violations: list[Violation] = []
    journal_path = PYTHON_ROOT / "runtime" / "journal.py"
    projection_path = PYTHON_ROOT / "core" / "run_projection.py"
    model_path = PYTHON_ROOT / "core" / "models" / "run.py"
    journal_text = journal_path.read_text(encoding="utf-8")
    projection_text = projection_path.read_text(encoding="utf-8")
    transition_text = (PYTHON_ROOT / "core" / "run_transitions.py").read_text(encoding="utf-8")
    model_text = model_path.read_text(encoding="utf-8")

    admit_parameters = inspect.signature(Journal.admit_run).parameters
    if tuple(admit_parameters) != ("self", "fleet_run_id", "action", "targets", "target"):
        violations.append(Violation(journal_path, "run admission must atomically bind run identity, intent and immutable targets"))
    if hasattr(Journal, "repository_completed"):
        violations.append(Violation(journal_path, "fleet completion must be atomic with operation commit, never a separate API"))

    for forbidden in (
        "self._runs",
        "self._latest_by_action",
        "self._targets_set",
        "self._active_fleet_run_id",
        "_validated_state",
        "_validated_progress",
    ):
        if forbidden in journal_text:
            violations.append(Violation(journal_path, f"journal SSOT forbids parallel mutable run state: {forbidden}"))

    for required in ("class RunTransition", "RUN_TRANSITIONS", "def transition_for("):
        if required not in transition_text:
            violations.append(Violation(PYTHON_ROOT / "core" / "run_transitions.py", f"explicit run transition policy missing {required!r}"))

    for required in (
        "def project_fleet_run(",
        "Fleet run event sequences must be contiguous and start at 1",
        "Fleet run event timestamps must be nondecreasing",
        "Fleet run event stream cannot continue after a terminal event",
        "Fleet run event stream must begin with RUN_ADMITTED carrying action and targets",
        "require_effect_attempt_transition",
        "Fleet run cannot complete before every captured target completes",
        "Operation report fleet_run_id does not match the owning fleet run",
        "Operation report action does not match the owning fleet run",
        "Operation report repository identity must match the captured target exactly",
    ):
        if required not in projection_text and required not in transition_text:
            violations.append(Violation(projection_path, f"run event projection is missing {required!r}"))

    for required in (
        "class FleetRunEvent",
        "validate_event_payload",
        "RUN_ADMITTED event targets must be unique",
        "validate_target_lineage",
        "validate_operation_lineage",
    ):
        if required not in model_text:
            violations.append(Violation(model_path, f"fleet run model lineage guard is missing {required!r}"))

    for forbidden in ("validate_status_projection", "Fleet progress total must be derived"):
        if forbidden in model_text:
            violations.append(Violation(model_path, f"fleet run lifecycle semantics belong to the event reducer, not model validators: {forbidden!r}"))

    forbidden_event_fields = {
        "repository", "status", "progress", "accepted_at", "started_at", "finished_at",
        "verdict", "reason_code", "phase", "risk", "policy_id",
    }
    duplicated = forbidden_event_fields & set(FleetRunEvent.model_fields)
    if duplicated:
        violations.append(Violation(model_path, f"fleet lifecycle events duplicate derived/upstream facts: {sorted(duplicated)}"))

    for path in PYTHON_ROOT.rglob("*.py"):
        if path in {model_path, projection_path} or "engine" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        if "FleetRunState(" in text or "FleetRunProgress(" in text:
            violations.append(Violation(path, "FleetRunState/progress may only be constructed by the canonical event projector"))
    return violations
