from pathlib import Path

from uv_fleet.core.models.enums import FleetScope
from uv_fleet.integrations.exclusions import StandaloneSQLiteExclusionStore
from uv_fleet.services.discovery import DiscoveryService


def test_discovery_is_identity_and_scope_only(tmp_path: Path) -> None:
    root = tmp_path / "repos"
    repository = root / "legacy"
    repository.mkdir(parents=True)
    (repository / "pyproject.toml").write_text("[project]\nname='legacy'\nversion='0.1.0'\n")
    (repository / ".git").mkdir()
    store = StandaloneSQLiteExclusionStore(tmp_path / "state.db")
    store.exclude(repository, "Legacy repository")
    exclusions = {
        record["path"]: {"reason": record["reason"], "excluded_at": record["excluded_at"]}
        for record in store.list()
    }

    repositories = DiscoveryService().discover([root], exclusions)

    assert len(repositories) == 1
    assert repositories[0].scope is FleetScope.EXCLUDED
    assert repositories[0].repository.path == repository.resolve()
    assert repositories[0].exclusion_reason == "Legacy repository"
    assert not hasattr(repositories[0], "branch")
