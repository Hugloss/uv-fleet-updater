from __future__ import annotations

from pathlib import Path

from uv_fleet.core.models.provenance import RepositoryStateFingerprint
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.engine.git import fingerprint


def baseline_for(repository: Path | RepositoryIdentity) -> RepositoryStateFingerprint:
    path = repository.path if isinstance(repository, RepositoryIdentity) else repository
    return fingerprint(path)
