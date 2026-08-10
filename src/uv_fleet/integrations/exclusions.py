from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path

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
        raise RuntimeError("UV Fleet state metadata is missing")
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


def read_exclusion(connection: sqlite3.Connection, repository: Path | str) -> dict[str, str] | None:
    row = connection.execute(
        "SELECT reason, excluded_at FROM exclusions WHERE path = ?",
        (canonical_path(repository),),
    ).fetchone()
    if row is None:
        return None
    return {"reason": str(row[0]), "excluded_at": str(row[1])}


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


class StandaloneSQLiteExclusionStore:
    """SQLite-backed exclusion policy shared by browser, CLI, and engine adapter."""

    def __init__(self, database: Path | None = None) -> None:
        self.path = (database or default_state_database()).expanduser().resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with self._connect() as connection:
            ensure_exclusion_schema(connection)
        if os.name != "nt":
            self.path.chmod(0o600)

    def get(self, repository: Path | str) -> dict[str, str] | None:
        with self._connect() as connection:
            return read_exclusion(connection, repository)

    def is_excluded(self, repository: Path | str) -> bool:
        return self.get(repository) is not None

    def exclude(self, repository: Path | str, reason: str = DEFAULT_REASON) -> dict[str, str]:
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            result = write_exclusion(connection, repository, reason)
            advance_state_revision(connection)
            return result

    def include(self, repository: Path | str) -> bool:
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            changed = delete_exclusion(connection, repository)
            advance_state_revision(connection)
            return changed

    def list(self) -> list[dict[str, str]]:
        with self._connect() as connection:
            return read_exclusions(connection)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=30.0)
        connection.execute("PRAGMA busy_timeout = 30000")
        return connection


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Manage UV Fleet repository exclusions")
    parser.add_argument("--database", type=Path, help="Override the local UV Fleet SQLite database")
    subparsers = parser.add_subparsers(dest="command", required=True)
    check = subparsers.add_parser("check")
    check.add_argument("--repo", required=True)
    exclude = subparsers.add_parser("exclude")
    exclude.add_argument("--repo", required=True)
    exclude.add_argument("--reason", default=DEFAULT_REASON)
    include = subparsers.add_parser("include")
    include.add_argument("--repo", required=True)
    subparsers.add_parser("list")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    store = StandaloneSQLiteExclusionStore(args.database)
    if args.command == "check":
        record = store.get(args.repo)
        if record is None:
            return 1
        print(json.dumps({"path": canonical_path(args.repo), **record}))
        return 0
    if args.command == "exclude":
        print(json.dumps(store.exclude(args.repo, args.reason)))
        return 0
    if args.command == "include":
        return 0 if store.include(args.repo) else 1
    for record in store.list():
        print(json.dumps(record))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
