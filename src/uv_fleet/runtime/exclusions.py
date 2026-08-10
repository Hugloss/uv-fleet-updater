from __future__ import annotations

import os
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path

from uv_fleet.core.errors import StateMetadataMissing

DEFAULT_REASON = "Excluded by user"
DEFAULT_DATABASE_NAME = "uv-fleet.db"


def default_state_database() -> Path:
    override = os.environ.get("UV_FLEET_DB")
    if override:
        return Path(override).expanduser().resolve()
    if os.name == "nt" and os.environ.get("LOCALAPPDATA"):
        base = Path(os.environ["LOCALAPPDATA"])
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        data_home = os.environ.get("XDG_DATA_HOME")
        base = Path(data_home).expanduser() if data_home else Path.home() / ".local" / "share"
    return (base / "uv-fleet-updater" / DEFAULT_DATABASE_NAME).resolve()


def canonical_path(path: Path | str) -> str:
    return str(Path(path).expanduser().resolve())


def ensure_exclusion_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS state_metadata (
            singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
            revision INTEGER NOT NULL CHECK (revision >= 0)
        );
        INSERT OR IGNORE INTO state_metadata(singleton, revision) VALUES (1, 0);

        CREATE TABLE IF NOT EXISTS exclusions (
            path TEXT PRIMARY KEY,
            reason TEXT NOT NULL,
            excluded_at TEXT NOT NULL
        );
        """
    )


def read_state_revision(connection: sqlite3.Connection) -> int:
    row = connection.execute("SELECT revision FROM state_metadata WHERE singleton = 1").fetchone()
    if row is None:
        raise StateMetadataMissing("UV Fleet state metadata is missing")
    return int(row[0])


def advance_state_revision(connection: sqlite3.Connection) -> int:
    connection.execute("UPDATE state_metadata SET revision = revision + 1 WHERE singleton = 1")
    return read_state_revision(connection)


def read_exclusions(connection: sqlite3.Connection) -> list[dict[str, str]]:
    rows = connection.execute(
        "SELECT path, reason, excluded_at FROM exclusions ORDER BY path COLLATE NOCASE"
    ).fetchall()
    return [
        {"path": str(row[0]), "reason": str(row[1]), "excluded_at": str(row[2])}
        for row in rows
    ]


def write_exclusion(
    connection: sqlite3.Connection, repository: Path | str, reason: str
) -> dict[str, str]:
    key = canonical_path(repository)
    record = {
        "reason": reason.strip() or DEFAULT_REASON,
        "excluded_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    connection.execute(
        """
        INSERT INTO exclusions(path, reason, excluded_at)
        VALUES (?, ?, ?)
        ON CONFLICT(path) DO UPDATE SET
            reason = excluded.reason,
            excluded_at = excluded.excluded_at
        """,
        (key, record["reason"], record["excluded_at"]),
    )
    return {"path": key, **record}


def delete_exclusion(connection: sqlite3.Connection, repository: Path | str) -> bool:
    cursor = connection.execute(
        "DELETE FROM exclusions WHERE path = ?",
        (canonical_path(repository),),
    )
    return cursor.rowcount > 0
