from fastapi.testclient import TestClient

from uv_fleet.api.app import create_app


def test_health_endpoint() -> None:
    client = TestClient(create_app())
    response = client.get("/api/health")
    assert response.status_code == 200
    assert "tools" in response.json()
