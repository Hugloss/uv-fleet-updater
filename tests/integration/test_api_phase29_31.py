from fastapi.testclient import TestClient

from uv_fleet.api.app import create_app


def test_workflow_crud_and_templates_are_durable_api_contract() -> None:
    with TestClient(create_app()) as client:
        template = client.get("/api/workflows/templates/daily-health")
        assert template.status_code == 200
        payload = template.json()
        assert payload["name"] == "Daily health"
        assert len(payload["steps"]) >= 4

        created = client.post("/api/workflows", json=payload)
        assert created.status_code == 201
        workflow = created.json()
        assert workflow["workflow_id"].startswith("workflow-")

        catalog = client.get("/api/workflows")
        assert catalog.status_code == 200
        assert catalog.json()["workflows"][0]["definition"]["workflow_id"] == workflow["workflow_id"]

        payload["name"] = "Morning health"
        updated = client.put(f"/api/workflows/{workflow['workflow_id']}", json=payload)
        assert updated.status_code == 200
        assert updated.json()["name"] == "Morning health"

        deleted = client.delete(f"/api/workflows/{workflow['workflow_id']}")
        assert deleted.status_code == 204
        assert client.get("/api/workflows").json()["workflows"] == []


def test_python_and_group_campaign_preview_validate_typed_target() -> None:
    with TestClient(create_app()) as client:
        python = client.get("/api/fleet/campaigns/python/3.13")
        group = client.get("/api/fleet/campaigns/group/dev")
        assert python.status_code == 200
        assert python.json()["target"] == {"kind": "python", "version": "3.13", "mode": "DEVELOPMENT"}
        assert group.status_code == 200
        assert group.json()["target"] == {"kind": "dependency_group", "group": "dev"}
