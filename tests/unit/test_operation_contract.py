from pathlib import Path

import pytest
from pydantic import ValidationError

from uv_fleet.core.models.operation import OperationAction, OperationReport
from uv_fleet.core.models.provenance import create_operation_provenance
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.policy import OPERATION_SCHEMA_VERSION


def base_report() -> dict[str, object]:
    repository = RepositoryIdentity(name="repo", path=Path("/tmp/repo"))
    return {
        "schema_version": OPERATION_SCHEMA_VERSION,
        "action": OperationAction.INIT,
        "provenance": create_operation_provenance(repository, fleet_run_id="fleet-test"),
        "repository": repository,
        "reason_code": "READY",
    }


def test_operation_report_forbids_unknown_top_level_fields() -> None:
    payload = base_report()
    payload["unexpected"] = True

    with pytest.raises(ValidationError):
        OperationReport.model_validate(payload)


def test_operation_report_forbids_unknown_nested_fields() -> None:
    payload = base_report()
    payload["validation"] = {"tests": "PASSED", "unexpected": True}

    with pytest.raises(ValidationError):
        OperationReport.model_validate(payload)


def test_operation_report_rejects_unknown_validation_state() -> None:
    payload = base_report()
    payload["validation"] = {"tests": "PASSSED"}

    with pytest.raises(ValidationError):
        OperationReport.model_validate(payload)


def test_operation_report_rejects_unknown_remote_state() -> None:
    payload = base_report()
    payload["git"] = {"remote_state": "UPTODATE"}

    with pytest.raises(ValidationError):
        OperationReport.model_validate(payload)


def test_operation_report_rejects_unknown_dependency_change_kind() -> None:
    payload = base_report()
    payload["dependencies"] = {
        "changes": [
            {
                "name": "example",
                "dependency_kind": "direct",
                "before": "1.0.0",
                "after": "1.1.0",
                "changes": ["VERSOIN"],
            }
        ]
    }

    with pytest.raises(ValidationError):
        OperationReport.model_validate(payload)


def test_operation_report_rejects_repository_identity_mismatch() -> None:
    payload = base_report()
    repository = payload["repository"]
    assert isinstance(repository, RepositoryIdentity)
    provenance = payload["provenance"].model_copy(update={"repository_id": "repo-wrong"})
    payload["provenance"] = provenance

    with pytest.raises(ValidationError, match="repository_id"):
        OperationReport.model_validate(payload)
