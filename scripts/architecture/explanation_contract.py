from __future__ import annotations

from architecture.common import PYTHON_ROOT, ROOT, Violation


def check_explanation_ssot_contract() -> list[Violation]:
    from uv_fleet.core.models.explanation import ReasonCode, reason_semantics
    from uv_fleet.core.models.run import FleetRunEvent

    violations: list[Violation] = []
    explanation_path = PYTHON_ROOT / "core" / "models" / "explanation.py"
    projection_path = PYTHON_ROOT / "core" / "projections" / "explanation.py"
    run_model_path = PYTHON_ROOT / "core" / "models" / "run.py"
    vocabulary_exporter = ROOT / "scripts" / "export_state_vocabulary.py"

    for reason in ReasonCode:
        try:
            semantics = reason_semantics(reason)
        except KeyError:
            violations.append(Violation(explanation_path, f"reason semantics missing for {reason.value}"))
            continue
        if reason.phase is not semantics.phase or reason.risk is not semantics.risk:
            violations.append(Violation(explanation_path, f"ReasonCode properties drifted for {reason.value}"))
        if reason.auto_fix_action is not semantics.auto_fix_action:
            violations.append(Violation(explanation_path, f"auto-fix semantics drifted for {reason.value}"))

    projection_text = projection_path.read_text(encoding="utf-8")
    if "_REASON_METADATA" in projection_text:
        violations.append(Violation(projection_path, "read-model layer must not own a second reason-semantics table"))
    if "reason_semantics(reason_code)" not in projection_text:
        violations.append(Violation(projection_path, "repository explanations must consume canonical reason semantics"))

    outcome_fields = {"policy_id", "verdict", "phase", "reason_code", "risk"}
    duplicated = outcome_fields & set(FleetRunEvent.model_fields)
    if duplicated:
        violations.append(
            Violation(run_model_path, f"run events duplicate canonical operation outcome fields: {sorted(duplicated)}")
        )

    exporter_text = vocabulary_exporter.read_text(encoding="utf-8")
    if '"reason_code": {' not in exporter_text or "reason_semantics(reason)" not in exporter_text:
        violations.append(Violation(vocabulary_exporter, "portable state vocabulary must export canonical reason semantics"))
    return violations
