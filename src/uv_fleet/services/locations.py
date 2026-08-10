from __future__ import annotations

from pathlib import Path

from uv_fleet.core.errors import LocationNotDirectory
from uv_fleet.runtime.state import LocalState


class LocationService:
    """Own durable configured repository locations."""

    def __init__(self, state: LocalState) -> None:
        self._state = state

    def list(self) -> list[Path]:
        return list(self._state.read_view().locations)

    def add(self, path: Path) -> list[Path]:
        resolved = path.expanduser().resolve()
        if not resolved.is_dir():
            raise LocationNotDirectory("Location must be an existing directory")
        return self._state.add_location(resolved)

    def remove(self, path: Path) -> list[Path]:
        return self._state.remove_location(path)
