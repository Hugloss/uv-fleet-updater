from __future__ import annotations

from pydantic import AwareDatetime

from architecture.common import PYTHON_ROOT, Violation


def check_provenance_contract() -> list[Violation]:
    from uv_fleet.core.models.fleet import FleetSnapshot
    from uv_fleet.core.models.operation import OperationReport
    from uv_fleet.core.models.provenance import OperationProvenance
    from uv_fleet.core.models.repository import RepositoryIdentity
    from uv_fleet.core.models.run import FleetRunEvent, FleetRunState

    violations: list[Violation] = []
    operation_path = PYTHON_ROOT / "core" / "models" / "operation.py"
    repository_path = PYTHON_ROOT / "core" / "models" / "repository.py"
    run_path = PYTHON_ROOT / "core" / "models" / "run.py"
    fleet_path = PYTHON_ROOT / "core" / "models" / "fleet.py"
    reporting_path = PYTHON_ROOT / "engine" / "reporting.py"
    fingerprint_path = PYTHON_ROOT / "engine" / "git.py"

    if OperationReport.model_fields["provenance"].annotation is not OperationProvenance:
        violations.append(Violation(operation_path, "OperationReport.provenance must be the operation provenance SSOT"))
    for forbidden in ("run_id", "generated_at"):
        if forbidden in OperationReport.model_fields:
            violations.append(Violation(operation_path, f"OperationReport must not restore ambiguous top-level {forbidden}"))
    if "repository_id" not in RepositoryIdentity.model_fields:
        violations.append(Violation(repository_path, "RepositoryIdentity must expose canonical repository_id"))
    if "provenance" not in FleetSnapshot.model_fields:
        violations.append(Violation(fleet_path, "FleetSnapshot must expose its source-operation provenance manifest"))
    if "fleet_run_id" not in FleetRunState.model_fields or "run_id" in FleetRunState.model_fields:
        violations.append(Violation(run_path, "FleetRunState must expose explicit fleet_run_id and no ambiguous run_id"))
    if "fleet_run_id" not in FleetRunEvent.model_fields or "run_id" in FleetRunEvent.model_fields:
        violations.append(Violation(run_path, "FleetRunEvent must expose explicit fleet_run_id and no ambiguous run_id"))

    view_path = PYTHON_ROOT / "runtime" / "journal_view.py"
    if "repository_id(repository)" not in view_path.read_text(encoding="utf-8"):
        violations.append(Violation(view_path, "JournalReadView must key repository queries through canonical repository_id"))

    provenance_path = PYTHON_ROOT / "core" / "models" / "provenance.py"
    provenance_text = provenance_path.read_text(encoding="utf-8")
    if "validate_state_id" not in provenance_text:
        violations.append(Violation(provenance_path, "repository fingerprint IDs must be validated from canonical content"))
    projection_provenance = PYTHON_ROOT / "core" / "projections" / "provenance.py"
    projection_provenance_text = projection_provenance.read_text(encoding="utf-8")
    if 'snapshot_id=stable_id("snapshot", payload)' not in projection_provenance_text:
        violations.append(Violation(projection_provenance, "fleet snapshot IDs must be built from canonical snapshot content"))
    if "validate_time_order" not in run_path.read_text(encoding="utf-8"):
        violations.append(Violation(run_path, "fleet lifecycle timestamps must enforce canonical ordering"))

    for field in ("accepted_at", "started_at", "finished_at"):
        _check_aware_datetime(FleetRunState, field, run_path, violations)
    _check_aware_datetime(FleetRunEvent, "generated_at", run_path, violations)

    reporting_text = reporting_path.read_text(encoding="utf-8")
    for token in ("OperationProvenance(", "operation_id=context.operation_id", "fleet_run_id=context.fleet_run_id", "repository_id=context.identity.repository_id"):
        if token not in reporting_text:
            violations.append(Violation(reporting_path, f"native engine provenance construction missing {token!r}"))
    if "RepositoryStateFingerprint(" not in fingerprint_path.read_text(encoding="utf-8"):
        violations.append(Violation(fingerprint_path, "native engine must capture typed repository fingerprints"))
    return violations


def _check_aware_datetime(model: type[object], field: str, path: object, violations: list[Violation]) -> None:
    annotation = model.model_fields[field].annotation  # type: ignore[attr-defined]
    if annotation is AwareDatetime:
        return
    if AwareDatetime not in getattr(annotation, "__args__", ()):
        violations.append(Violation(path, f"{model.__name__}.{field} must use timezone-aware datetime provenance"))
