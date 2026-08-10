from fastapi.testclient import TestClient

from uv_fleet.api.app import create_app


def test_api_errors_use_stable_machine_envelope() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/api/fleet/runs/fleet-does-not-exist")

    assert response.status_code == 404
    payload = response.json()
    assert payload["code"] == "RUN_NOT_FOUND"
    assert payload["message"] == "Unknown fleet run: fleet-does-not-exist"
    assert payload["retryable"] is False
    assert payload["details"] == {}
    assert payload["request_id"].startswith("request-")
    assert response.headers["x-request-id"] == payload["request_id"]


def test_validation_errors_use_same_envelope() -> None:
    with TestClient(create_app()) as client:
        response = client.post("/api/fleet/runs", json={"action": "not-an-action"})

    assert response.status_code == 422
    payload = response.json()
    assert payload["code"] == "VALIDATION_ERROR"
    assert payload["message"] == "Request validation failed"
    assert payload["retryable"] is False
    assert payload["details"]["errors"]
    assert payload["request_id"].startswith("request-")


def test_successful_responses_also_publish_request_correlation() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/api/health")

    assert response.status_code == 200
    assert response.headers["x-request-id"].startswith("request-")


def test_filesystem_failures_use_domain_error_envelope(tmp_path) -> None:
    missing = tmp_path / "does-not-exist"
    with TestClient(create_app()) as client:
        response = client.get("/api/filesystem/browse", params={"path": str(missing)})

    assert response.status_code == 400
    payload = response.json()
    assert payload["code"] == "FILESYSTEM_BROWSE_ERROR"
    assert payload["request_id"] == response.headers["x-request-id"]
