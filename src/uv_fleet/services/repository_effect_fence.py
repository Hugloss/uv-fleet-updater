from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from uv_fleet.core.errors import RepositoryStateChanged
from uv_fleet.core.models.provenance import RepositoryStateFingerprint
from uv_fleet.engine.errors import OperationCancelledError
from uv_fleet.engine.git import fingerprint


class RepositoryEffectFence:
    """Verify cancellation and repository identity immediately before effects are admitted."""

    def verify(
        self,
        repository: Path,
        baseline: RepositoryStateFingerprint,
        cancel_requested: Callable[[], bool],
    ) -> None:
        if cancel_requested():
            raise OperationCancelledError("Operation cancellation requested before effects started")
        current = fingerprint(repository, cancel_requested)
        if current.state_id != baseline.state_id:
            raise RepositoryStateChanged(
                "Repository changed after its durable baseline was captured; effects were not started"
            )
        if cancel_requested():
            raise OperationCancelledError("Operation cancellation requested before effects started")
