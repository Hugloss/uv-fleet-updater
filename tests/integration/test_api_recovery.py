from pathlib import Path

from fastapi.testclient import TestClient

from tests.factories.repository_state import baseline_for
from uv_fleet.api import dependencies
from uv_fleet.api.app import create_app
from uv_fleet.core.vocabulary import CommandSafety, OperationAction


def test_recovery_status_and_reconciliation_api(tmp_path: Path) -> None:
    runtime = dependencies.application()
    repository = tmp_path / "repo"
    repository.mkdir()
    (repository / "pyproject.toml").write_text("[project]\nname='fixture'\n", encoding="utf-8")
    attempt = runtime.direct_attempts.begin(
        repository,
        OperationAction.UPDATE,
        target=None,
        safety=CommandSafety.WORKTREE_MUTATION,
        baseline=baseline_for(repository),
    )
    runtime.direct_attempts.start_effect(attempt.operation_id)
    runtime.direct_attempts.mark_unknown(attempt.operation_id, note="process ended")

    with TestClient(create_app()) as client:
        before = client.get("/api/recovery")
        reconciled = client.post(f"/api/recovery/direct-attempts/{attempt.operation_id}/reconcile")
        after = client.get("/api/recovery")

    assert before.status_code == 200
    assert before.json()["unresolved_direct_attempts"]
    assert reconciled.status_code == 200
    assert reconciled.json()["status"] == "CONFIRMED_NOT_APPLIED"
    assert after.status_code == 200
    assert after.json()["unresolved_direct_attempts"] == []


def test_recovery_acknowledgement_requires_reconciliation(tmp_path: Path) -> None:
    runtime = dependencies.application()
    repository = tmp_path / "repo"
    repository.mkdir()
    (repository / "pyproject.toml").write_text("[project]\nname='fixture'\n", encoding="utf-8")
    attempt = runtime.direct_attempts.begin(
        repository,
        OperationAction.UPDATE,
        target=None,
        safety=CommandSafety.WORKTREE_MUTATION,
        baseline=baseline_for(repository),
    )
    runtime.direct_attempts.start_effect(attempt.operation_id)
    runtime.direct_attempts.mark_unknown(attempt.operation_id, note="process ended")
    (repository / "pyproject.toml").write_text("[project]\nname='changed'\n", encoding="utf-8")

    with TestClient(create_app()) as client:
        premature = client.post(
            f"/api/recovery/direct-attempts/{attempt.operation_id}/acknowledge",
            json={"note": "too early"},
        )
        reconciled = client.post(f"/api/recovery/direct-attempts/{attempt.operation_id}/reconcile")
        acknowledged = client.post(
            f"/api/recovery/direct-attempts/{attempt.operation_id}/acknowledge",
            json={"note": "inspected"},
        )

    assert premature.status_code == 409
    assert reconciled.json()["status"] == "PARTIALLY_APPLIED"
    assert acknowledged.status_code == 200
    assert acknowledged.json()["status"] == "ACKNOWLEDGED"
