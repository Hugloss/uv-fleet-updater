from __future__ import annotations

import sqlite3

from uv_fleet.core.errors import RuntimeSafetyStale, StateMetadataMissing


def ensure_state_revision_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS state_metadata (
            singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
            revision INTEGER NOT NULL CHECK (revision >= 0)
        );
        INSERT OR IGNORE INTO state_metadata(singleton, revision) VALUES (1, 0);
        """
    )


def read_state_revision(connection: sqlite3.Connection) -> int:
    row = connection.execute("SELECT revision FROM state_metadata WHERE singleton = 1").fetchone()
    if row is None:
        raise StateMetadataMissing("UV Fleet state metadata is missing")
    return int(row[0])


def require_state_revision(connection: sqlite3.Connection, expected_revision: int) -> None:
    current = read_state_revision(connection)
    if current != expected_revision:
        raise RuntimeSafetyStale(
            f"Durable state changed after runtime safety proof: expected revision {expected_revision}, current {current}"
        )


def advance_state_revision(connection: sqlite3.Connection) -> int:
    connection.execute("UPDATE state_metadata SET revision = revision + 1 WHERE singleton = 1")
    return read_state_revision(connection)
