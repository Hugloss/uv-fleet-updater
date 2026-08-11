from __future__ import annotations

from pathlib import Path

from uv_fleet.core.identity import new_operation_id
from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.operation import OperationExecution, OperationReport
from uv_fleet.core.models.provenance import OperationProvenance
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.models.target import DependencyGroupTarget, PythonTarget
from uv_fleet.core.time import utc_now
from uv_fleet.core.vocabulary import ExecutionStatus, FleetScope, OperationAction, PythonCampaignMode, Verdict
from uv_fleet.engine.command import run_command


class ReviewPreparationRunner:
    """Prepare a review branch/commit for an already-updated campaign target."""

    def run(
        self,
        repository: Path,
        target: PythonTarget | DependencyGroupTarget,
        *,
        fleet_run_id: str | None,
        operation_id: str | None = None,
    ) -> OperationExecution:
        identity = RepositoryIdentity(name=repository.name, path=repository)
        operation_id = operation_id or new_operation_id()
        started_at = utc_now()
        expected = {"uv.lock"}
        if isinstance(target, PythonTarget):
            expected.add(
                ".python-version"
                if target.mode is PythonCampaignMode.DEVELOPMENT
                else "pyproject.toml"
            )
            label = f"python-{target.version.replace('.', '-')}"
            message = f"chore(python): target Python {target.version}"
        else:
            label = f"group-{target.group}"
            message = f"chore(deps): update {target.group} dependency group"
        status = run_command("git", "status", "--porcelain", cwd=repository)
        changed = {_status_path(line) for line in status.stdout.splitlines() if line.strip()}
        unexpected = changed - expected
        success = status.returncode == 0 and bool(changed) and not unexpected
        stdout = status.stdout
        stderr = ""
        if success:
            suffix = (fleet_run_id or operation_id).split("-")[-1][:8]
            branch = f"chore/uv-fleet/{label}-{suffix}"
            for argv in (
                ("git", "switch", "-c", branch),
                ("git", "add", *sorted(changed)),
                ("git", "diff", "--cached", "--check"),
                ("git", "commit", "-m", message),
            ):
                result = run_command(*argv, cwd=repository, timeout=120)
                stdout = result.stdout
                stderr = result.stderr
                if result.returncode != 0:
                    success = False
                    break
        report = OperationReport(
            action=OperationAction.PREPARE_REVIEW,
            target=target,
            provenance=OperationProvenance(
                operation_id=operation_id,
                fleet_run_id=fleet_run_id,
                started_at=started_at,
                finished_at=utc_now(),
                repository_id=identity.repository_id,
                before=None,
                after=None,
            ),
            repository=identity,
            execution_status=ExecutionStatus.COMPLETED if success else ExecutionStatus.FAILED,
            repository_verdict=Verdict.READY if success else Verdict.FAILED,
            reason_code=(
                ReasonCode.REVIEW_PREPARED if success else ReasonCode.UNEXPECTED_FILE_CHANGES
            ),
            scope=FleetScope.INCLUDED,
        )
        return OperationExecution(
            returncode=0 if success else 1,
            stdout=stdout,
            stderr=stderr,
            report=report,
        )


def _status_path(line: str) -> str:
    value = line[3:].strip()
    if " -> " in value:
        value = value.split(" -> ", 1)[1]
    return value.strip('"')
