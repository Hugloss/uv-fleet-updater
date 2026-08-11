from pathlib import Path

import pytest

from uv_fleet.api import dependencies


def clear_dependency_caches() -> None:
    runtime = dependencies.application.cache_info().currsize
    if runtime:
        try:
            dependencies.application().shutdown(wait_for_runs=False)
        except Exception:
            pass
    dependencies.application.cache_clear()


@pytest.fixture(autouse=True)
def isolated_local_database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("UV_FLEET_DB", str(tmp_path / "uv-fleet.db"))
    clear_dependency_caches()
    yield
    clear_dependency_caches()
