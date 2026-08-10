import subprocess
from pathlib import Path

from fastapi.testclient import TestClient

from uv_fleet.api.app import create_app


def test_browser_exclusion_is_shared_local_policy(tmp_path: Path) -> None:
    database = tmp_path / "uv-fleet.db"
    root = tmp_path / "repos"
    repository = root / "api"
    repository.mkdir(parents=True)
    (repository / "pyproject.toml").write_text("[project]\nname='api'\nversion='0.1.0'\n")
    subprocess.run(["git", "init", "-q", "-b", "main", str(repository)], check=True)

    client = TestClient(create_app())
    assert client.post("/api/locations", json={"path": str(root)}).status_code == 200
    initial = client.get("/api/repositories").json()
    assert initial[0]["scope"] == "INCLUDED"

    response = client.post(
        "/api/repositories/exclude",
        json={"repository": str(repository), "reason": "Legacy service"},
    )
    assert response.status_code == 200
    assert response.json()["scope"] == "EXCLUDED"

    refreshed = client.get("/api/fleet").json()
    assert refreshed["summary"]["excluded"] == 1
    assert refreshed["repositories"][0]["init"] is None
    assert database.exists()

    response = client.post("/api/repositories/include", json={"repository": str(repository)})
    assert response.status_code == 200
    assert response.json()["scope"] == "INCLUDED"
