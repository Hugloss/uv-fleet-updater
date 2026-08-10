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
    shell_path = PYTHON_ROOT / "engine" / "uv-fleet-updater.sh"
    shell_root = PYTHON_ROOT / "engine" / "shell"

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
    view_text = view_path.read_text(encoding="utf-8")
    if "repository_key = repository_id(repository)" not in view_text:
        violations.append(Violation(view_path, "JournalReadView must key repository queries through canonical repository_id"))

    provenance_path = PYTHON_ROOT / "core" / "models" / "provenance.py"
    provenance_text = provenance_path.read_text(encoding="utf-8")
    if "validate_state_id" not in provenance_text:
        violations.append(Violation(provenance_path, "repository fingerprint IDs must be validated from canonical content"))
    fleet_text = fleet_path.read_text(encoding="utf-8")
    if "validate_derived_read_model" not in fleet_text:
        violations.append(Violation(fleet_path, "fleet snapshot IDs must be validated from canonical snapshot content"))
    if "validate_time_order" not in run_path.read_text(encoding="utf-8"):
        violations.append(Violation(run_path, "fleet lifecycle timestamps must enforce canonical ordering"))

    _check_aware_datetime(FleetRunState, "accepted_at", run_path, violations)
    _check_aware_datetime(FleetRunState, "started_at", run_path, violations)
    _check_aware_datetime(FleetRunState, "finished_at", run_path, violations)
    _check_aware_datetime(FleetRunEvent, "generated_at", run_path, violations)

    shell = shell_path.read_text(encoding="utf-8") + "\n" + "\n".join(
        path.read_text(encoding="utf-8") for path in sorted(shell_root.glob("*.sh"))
    )
    required_shell = (
        '"provenance": %s',
        '"repository_id": "%s"',
        "UV_FLEET_OPERATION_ID",
        "UV_FLEET_FLEET_RUN_ID",
        "PROVENANCE_BEFORE_JSON",
        "capture_repository_state",
    )
    for token in required_shell:
        if token not in shell:
            violations.append(Violation(shell_path, f"engine provenance output is missing {token}"))
    if 'printf \'  "run_id":' in shell or 'printf \'  "generated_at":' in shell:
        violations.append(Violation(shell_path, "engine operation reports must not emit legacy top-level run_id/generated_at"))
    if "UV_FLEET_RUN_ID" in shell:
        violations.append(Violation(shell_path, "engine must not reintroduce ambiguous UV_FLEET_RUN_ID; use fleet/operation identity"))
    return violations


def _check_aware_datetime(
    model: type[object],
    field: str,
    path: object,
    violations: list[Violation],
) -> None:
    annotation = model.model_fields[field].annotation  # type: ignore[attr-defined]
    if annotation is AwareDatetime:
        return
    args = getattr(annotation, "__args__", ())
    if AwareDatetime not in args:
        violations.append(Violation(path, f"{model.__name__}.{field} must use timezone-aware datetime provenance"))
