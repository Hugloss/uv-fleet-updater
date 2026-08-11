from __future__ import annotations

import sqlite3

import pytest

from uv_fleet.core.errors import DatabaseSchemaMismatch
from uv_fleet.core.models.operation import OperationReport
from uv_fleet.runtime.database import DATABASE_SCHEMA_VERSION, LocalDatabase


def test_prelive_database_uses_one_genesis_schema(tmp_path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    assert DATABASE_SCHEMA_VERSION == 1
    with sqlite3.connect(database.path) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 1


def test_stale_prelive_database_is_rejected_instead_of_migrated(tmp_path) -> None:
    path = tmp_path / "state.db"
    with sqlite3.connect(path) as connection:
        connection.execute("PRAGMA user_version = 7")
    with pytest.raises(DatabaseSchemaMismatch, match="Delete the local UV Fleet database"):
        LocalDatabase(path)


def test_operation_report_has_no_compatibility_schema_field() -> None:
    assert "schema_version" not in OperationReport.model_fields
