import sqlite3
from pathlib import Path

from uv_fleet.integrations.exclusions import (
    StandaloneSQLiteExclusionStore,
    read_state_revision,
)


def test_exclusion_store_round_trip(tmp_path: Path) -> None:
    database = tmp_path / "state.db"
    repository = tmp_path / "repo"
    repository.mkdir()
    store = StandaloneSQLiteExclusionStore(database)

    record = store.exclude(repository, "Temporarily unsupported")

    assert record["path"] == str(repository.resolve())
    assert store.get(repository) is not None
    assert store.is_excluded(repository)
    assert store.list()[0]["reason"] == "Temporarily unsupported"
    assert store.include(repository)
    assert store.get(repository) is None


def test_exclusion_store_is_shared_by_new_instances(tmp_path: Path) -> None:
    database = tmp_path / "state.db"
    repository = tmp_path / "repo"
    repository.mkdir()

    StandaloneSQLiteExclusionStore(database).exclude(repository, "Legacy repo")

    record = StandaloneSQLiteExclusionStore(database).get(repository)
    assert record is not None
    assert record["reason"] == "Legacy repo"
    assert record["excluded_at"]


def test_standalone_exclusion_store_advances_shared_state_revision(tmp_path: Path) -> None:
    database = tmp_path / "state.db"
    store = StandaloneSQLiteExclusionStore(database)
    repository = tmp_path / "repo"
    repository.mkdir()

    with sqlite3.connect(database) as connection:
        before = read_state_revision(connection)
    store.exclude(repository, "standalone")
    with sqlite3.connect(database) as connection:
        after = read_state_revision(connection)

    assert after > before
