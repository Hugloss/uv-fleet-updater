from __future__ import annotations

import hashlib
import json
import uuid
from pathlib import Path
from typing import Any


def canonical_repository_path(path: Path | str) -> Path:
    return Path(path).expanduser().resolve()


def repository_id(path: Path | str) -> str:
    canonical = str(canonical_repository_path(path))
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:20]
    return f"repo-{digest}"


def new_operation_id() -> str:
    return f"op-{uuid.uuid4().hex}"


def new_fleet_run_id() -> str:
    return f"fleet-{uuid.uuid4().hex}"


def workflow_step_fleet_run_id(workflow_run_id: str, step_index: int) -> str:
    """Stable FleetRun identity for one logical workflow step attempt."""
    return stable_id("fleet", {"workflow_run_id": workflow_run_id, "step_index": step_index})


def repository_attempt_operation_id(fleet_run_id: str, repository_id: str) -> str:
    """Stable operation identity for one captured repository attempt in a FleetRun."""
    return stable_id(
        "op",
        {"fleet_run_id": fleet_run_id, "repository_id": repository_id},
    )


def stable_id(prefix: str, payload: Any) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return f"{prefix}-{hashlib.sha256(encoded).hexdigest()}"
