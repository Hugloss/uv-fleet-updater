from __future__ import annotations

import re
import shutil
import tempfile
from collections.abc import Callable
from pathlib import Path

from uv_fleet.core.identity import new_operation_id
from uv_fleet.core.models.operation import OperationExecution, ValidationResult
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.models.target import PythonTarget
from uv_fleet.core.time import utc_now
from uv_fleet.core.vocabulary import OperationAction, PythonCampaignMode
from uv_fleet.engine.command import CommandCancelledError, CommandResult, run_command
from uv_fleet.engine.errors import OperationCancelledError
from uv_fleet.integrations.campaign_reporting import build_campaign_execution
from uv_fleet.integrations.campaign_validation import validate_campaign

_REQUIRES_SIMPLE = re.compile(r'(?m)^(\s*requires-python\s*=\s*["\'])>=\s*([^,"\']+)([^"\']*)(["\']\s*)$')


class PythonCampaignRunner:
    """Execute Python-target PLAN/UPDATE semantics only."""

    def run(
        self,
        repository: Path,
        action: OperationAction,
        target: PythonTarget,
        *,
        fleet_run_id: str | None,
        operation_id: str | None = None,
        cancel_requested: Callable[[], bool] | None,
    ) -> OperationExecution:
        identity = RepositoryIdentity(name=repository.name, path=repository)
        operation_id = operation_id or new_operation_id()
        started_at = utc_now()
        before = self._files(repository, target)
        try:
            result = self._execute(repository, action, target, cancel_requested)
        except CommandCancelledError as exc:
            raise OperationCancelledError(str(exc)) from exc
        after = self._files(repository, target)
        validation = (
            validate_campaign(repository, target, cancel_requested)
            if result.returncode == 0 and action is OperationAction.UPDATE
            else ValidationResult()
        )
        return build_campaign_execution(
            identity=identity,
            operation_id=operation_id,
            fleet_run_id=fleet_run_id,
            started_at=started_at,
            action=action,
            target=target,
            result=result,
            changed=before != after,
            validation=validation,
        )

    def _execute(
        self,
        repository: Path,
        action: OperationAction,
        target: PythonTarget,
        cancel_requested: Callable[[], bool] | None,
    ) -> CommandResult:
        if action is OperationAction.PLAN:
            return self._plan(repository, target, cancel_requested)
        if target.mode is PythonCampaignMode.DEVELOPMENT:
            pin = run_command(
                "uv", "python", "pin", target.version,
                cwd=repository, timeout=120, cancel_requested=cancel_requested,
            )
            if pin.returncode != 0:
                return pin
        else:
            try:
                self._update_requires_python(repository / "pyproject.toml", target.version)
            except ValueError as exc:
                return CommandResult(2, "", str(exc))
        return run_command(
            "uv", "lock", "--python", target.version,
            cwd=repository, timeout=3600, cancel_requested=cancel_requested,
        )

    def _plan(
        self,
        repository: Path,
        target: PythonTarget,
        cancel_requested: Callable[[], bool] | None,
    ) -> CommandResult:
        if target.mode is PythonCampaignMode.DEVELOPMENT:
            return run_command(
                "uv", "sync", "--dry-run", "--python", target.version,
                cwd=repository, timeout=3600, cancel_requested=cancel_requested,
            )
        with tempfile.TemporaryDirectory(prefix="uv-fleet-python-plan-") as temporary:
            candidate = Path(temporary) / repository.name
            shutil.copytree(
                repository,
                candidate,
                ignore=shutil.ignore_patterns(".git", ".venv", "__pycache__"),
            )
            try:
                self._update_requires_python(candidate / "pyproject.toml", target.version)
            except ValueError as exc:
                return CommandResult(2, "", str(exc))
            return run_command(
                "uv", "lock", "--python", target.version, "--dry-run",
                cwd=candidate, timeout=3600, cancel_requested=cancel_requested,
            )

    @staticmethod
    def _update_requires_python(path: Path, version: str) -> None:
        text = path.read_text(encoding="utf-8")
        match = _REQUIRES_SIMPLE.search(text)
        if match is None:
            raise ValueError(
                "requires-python must be a simple >= lower bound "
                "(optionally with an upper bound) for automatic migration"
            )
        suffix = match.group(3)
        replacement = f"{match.group(1)}>={version}{suffix}{match.group(4)}"
        path.write_text(text[: match.start()] + replacement + text[match.end() :], encoding="utf-8")

    @staticmethod
    def _files(repository: Path, target: PythonTarget) -> tuple[bytes | None, ...]:
        names = [
            "uv.lock",
            ".python-version" if target.mode is PythonCampaignMode.DEVELOPMENT else "pyproject.toml",
        ]
        return tuple(
            (repository / name).read_bytes() if (repository / name).is_file() else None
            for name in names
        )
