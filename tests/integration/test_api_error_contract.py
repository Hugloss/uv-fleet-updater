from fastapi.testclient import TestClient

from uv_fleet.api.app import create_app


def test_api_errors_use_stable_machine_envelope() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/api/fleet/runs/fleet-does-not-exist")

    assert response.status_code == 404
    assert response.json() == {
        "code": "NOT_FOUND",
        "message": "'Unknown fleet run: fleet-does-not-exist'",
        "retryable": False,
        "details": {},
    }


def test_validation_errors_use_same_envelope() -> None:
    with TestClient(create_app()) as client:
        response = client.post("/api/fleet/runs", json={"action": "not-an-action"})

    assert response.status_code == 422
    payload = response.json()
    assert payload["code"] == "VALIDATION_ERROR"
    assert payload["message"] == "Request validation failed"
    assert payload["retryable"] is False
    assert payload["details"]["errors"]
