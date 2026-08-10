from pathlib import Path

import pytest

from uv_fleet.api import dependencies


def clear_dependency_caches() -> None:
    dependencies.run_manager.cache_clear()
    dependencies.fleet_service.cache_clear()
    dependencies.dependency_campaign_service.cache_clear()
    dependencies.campaign_service.cache_clear()
    dependencies.command_center_service.cache_clear()
    dependencies.security_service.cache_clear()
    dependencies.migration_service.cache_clear()
    dependencies.capability_executor.cache_clear()
    dependencies.repository_service.cache_clear()
    dependencies.discovery_service.cache_clear()
    dependencies.location_service.cache_clear()
    dependencies.filesystem_service.cache_clear()
    dependencies.execution_coordinator.cache_clear()
    dependencies.journal.cache_clear()
    dependencies.local_state.cache_clear()
    dependencies.local_database.cache_clear()
    dependencies.system_health_service.cache_clear()
    dependencies.workflow_scheduler.cache_clear()
    dependencies.workflow_service.cache_clear()
    dependencies.workflow_store.cache_clear()


@pytest.fixture(autouse=True)
def isolated_local_database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("UV_FLEET_DB", str(tmp_path / "uv-fleet.db"))
    clear_dependency_caches()
    yield
    clear_dependency_caches()
