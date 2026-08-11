from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from uv_fleet.core.errors import DatabaseSchemaMismatch
from uv_fleet.runtime.exclusions import default_state_database, ensure_exclusion_schema
from uv_fleet.runtime.durable_revision import advance_durable_revision, ensure_durable_revision_schema, read_durable_revision

DATABASE_SCHEMA_VERSION = 1

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS locations (
    path TEXT PRIMARY KEY,
    position INTEGER NOT NULL UNIQUE,
    added_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS execution_lease (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    lease_token TEXT NOT NULL UNIQUE,
    owner_session_id TEXT NOT NULL,
    owner_pid INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('DIRECT', 'FLEET')),
    fleet_run_id TEXT,
    acquired_at TEXT NOT NULL,
    heartbeat_at TEXT NOT NULL,
    cancel_requested_at TEXT,
    CHECK (
        (kind = 'DIRECT' AND fleet_run_id IS NULL)
        OR (kind = 'FLEET' AND fleet_run_id IS NOT NULL)
    )
);

CREATE TABLE IF NOT EXISTS journal_entries (
    revision INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('OPERATION', 'RUN_EVENT', 'FLEET_OPERATION')),
    report_json TEXT,
    event_json TEXT,
    committed_at TEXT NOT NULL,
    previous_hash TEXT NOT NULL CHECK (length(previous_hash) = 64),
    fact_hash TEXT NOT NULL UNIQUE CHECK (length(fact_hash) = 64),
    CHECK (
        (kind = 'OPERATION' AND report_json IS NOT NULL AND event_json IS NULL)
        OR (kind = 'RUN_EVENT' AND report_json IS NULL AND event_json IS NOT NULL)
        OR (kind = 'FLEET_OPERATION' AND report_json IS NOT NULL AND event_json IS NOT NULL)
    )
);


CREATE TABLE IF NOT EXISTS direct_operation_attempts (
    operation_id TEXT PRIMARY KEY,
    repository_id TEXT NOT NULL,
    repository_path TEXT NOT NULL,
    action TEXT NOT NULL,
    target_json TEXT,
    safety TEXT NOT NULL CHECK (safety IN ('READ_ONLY', 'ENVIRONMENT_MUTATION', 'WORKTREE_MUTATION')),
    status TEXT NOT NULL CHECK (status IN (
        'CLAIMED', 'EFFECT_STARTED', 'COMPLETED', 'OUTCOME_UNKNOWN', 'RECONCILING',
        'CONFIRMED_NOT_APPLIED', 'PARTIALLY_APPLIED', 'INDETERMINATE', 'ACKNOWLEDGED'
    )),
    baseline_json TEXT NOT NULL,
    reconciliation_json TEXT,
    record_version INTEGER NOT NULL DEFAULT 0,
    started_at TEXT NOT NULL,
    resolved_at TEXT,
    note TEXT
);
CREATE INDEX IF NOT EXISTS direct_attempt_repository_order
    ON direct_operation_attempts(repository_id, started_at DESC);

CREATE TABLE IF NOT EXISTS workflow_definitions (
    workflow_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    enabled INTEGER NOT NULL CHECK (enabled IN (0, 1)),
    interval_minutes INTEGER,
    run_on_start INTEGER NOT NULL CHECK (run_on_start IN (0, 1)),
    stop_on_attention INTEGER NOT NULL CHECK (stop_on_attention IN (0, 1)),
    steps_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS workflow_executions (
    workflow_run_id TEXT PRIMARY KEY,
    workflow_id TEXT NOT NULL,
    plan_json TEXT NOT NULL,
    status TEXT NOT NULL,
    step_index INTEGER NOT NULL,
    fleet_run_ids_json TEXT NOT NULL,
    attention_count INTEGER NOT NULL DEFAULT 0,
    failure_json TEXT,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    record_version INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS workflow_execution_order
    ON workflow_executions(workflow_id, started_at DESC);
CREATE UNIQUE INDEX IF NOT EXISTS workflow_one_active_execution
    ON workflow_executions(workflow_id) WHERE finished_at IS NULL;
"""


def default_database_path() -> Path:
    return default_state_database()


class LocalDatabase:
    """One SQLite database and runtime-session identity for all durable local facts."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = (path or default_database_path()).expanduser().resolve()
        self.session_id = f"session-{uuid4().hex}"
        self._initialize()

    @contextmanager
    def transaction(
        self,
        *,
        write: bool = False,
        revisioned: bool = True,
    ) -> Iterator[sqlite3.Connection]:
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield connection
            if write and revisioned:
                advance_durable_revision(connection)
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def durable_revision(self) -> int:
        with self.transaction() as connection:
            return read_durable_revision(connection)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=30.0, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 30000")
        return connection

    def _initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        connection = self._connect()
        try:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute("PRAGMA synchronous = FULL")
            version = int(connection.execute("PRAGMA user_version").fetchone()[0])
            if version not in {0, DATABASE_SCHEMA_VERSION}:
                raise DatabaseSchemaMismatch(
                    f"Unsupported pre-live database schema {version}; "
                    f"expected {DATABASE_SCHEMA_VERSION}. Delete the local UV Fleet database and restart."
                )
            connection.executescript(_SCHEMA_SQL)
            ensure_durable_revision_schema(connection)
            ensure_exclusion_schema(connection)
            connection.execute(f"PRAGMA user_version = {DATABASE_SCHEMA_VERSION}")
            connection.commit()
        finally:
            connection.close()
        if os.name != "nt":
            self.path.chmod(0o600)
