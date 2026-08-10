from pathlib import Path

from fastapi.testclient import TestClient

from uv_fleet.api.app import create_app


def test_fleet_snapshot_does_not_infer_readiness_during_discovery(tmp_path: Path) -> None:
    root = tmp_path / "repos"
    repository = root / "api"
    repository.mkdir(parents=True)
    (repository / ".git").mkdir()
    (repository / "pyproject.toml").write_text("[project]\nname='api'\nversion='0.1.0'\n")

    client = TestClient(create_app())
    assert client.post("/api/locations", json={"path": str(root)}).status_code == 200

    snapshot = client.get("/api/fleet").json()

    assert snapshot["summary"]["included"] == 1
    assert snapshot["summary"]["not_checked"] == 1
    assert snapshot["summary"]["ready_for_update"] == 0
    assert snapshot["repositories"][0]["init"] is None
    assert snapshot["repositories"][0]["guidance"]["reason_code"] == "NOT_CHECKED"


def test_attention_and_dependency_campaign_are_current_state_projections(tmp_path: Path) -> None:
    root = tmp_path / "repos"
    repository = root / "api"
    repository.mkdir(parents=True)
    (repository / ".git").mkdir()
    (repository / "pyproject.toml").write_text(
        '[project]\nname="api"\nversion="0.1.0"\ndependencies=["httpx>=0.27"]\n',
        encoding="utf-8",
    )
    (repository / "uv.lock").write_text(
        'version = 1\n[[package]]\nname = "httpx"\nversion = "0.27.2"\n',
        encoding="utf-8",
    )

    client = TestClient(create_app())
    assert client.post("/api/locations", json={"path": str(root)}).status_code == 200

    snapshot = client.get("/api/fleet").json()
    assert snapshot["attention"]["healthy"] == 0
    assert snapshot["attention"]["action_required"] == 1
    assert snapshot["attention"]["groups"][0]["reason_code"] == "NOT_CHECKED"

    campaign = client.get("/api/fleet/campaigns/dependency/HTTPX")
    assert campaign.status_code == 200
    payload = campaign.json()
    assert payload["target"] == {"kind": "dependency", "package": "httpx"}
    assert payload["affected"] == 1
    assert payload["ready"] == 0
    assert payload["safe_for_update"] == 0
    assert payload["repositories"][0]["dependency_kind"] == "direct"
    assert payload["repositories"][0]["safe_for_update"] is False


def test_uv_control_plane_read_endpoints_are_backend_projections(tmp_path: Path) -> None:
    root = tmp_path / "repos"
    repository = root / "api"
    repository.mkdir(parents=True)
    (repository / ".git").mkdir()
    (repository / "pyproject.toml").write_text(
        '[project]\nname="api"\nversion="0.1.0"\n',
        encoding="utf-8",
    )

    client = TestClient(create_app())
    assert client.post("/api/locations", json={"path": str(root)}).status_code == 200

    capabilities = client.get("/api/capabilities")
    assert capabilities.status_code == 200
    capability_payload = capabilities.json()
    capability_ids = {item["capability_id"] for item in capability_payload}
    assert {"initialize", "dependency-update", "recipe:audit", "adopt-uv"} <= capability_ids
    assert "git-ready" not in capability_ids

    commands = client.get("/api/fleet/recipes")
    assert commands.status_code == 200
    command_payload = commands.json()
    assert command_payload["recipes"]
    assert {row["spec"]["recipe"] for row in command_payload["recipes"]} >= {"LOCK_CHECK", "AUDIT", "SBOM"}

    security = client.get("/api/fleet/security")
    assert security.status_code == 200
    assert security.json()["repositories"] == 1
    assert security.json()["audited"] == 0

    migration = client.get("/api/fleet/adopt-uv")
    assert migration.status_code == 200
    assert migration.json()["discovered"] == 1
    assert migration.json()["safe_automatic"] == 1
