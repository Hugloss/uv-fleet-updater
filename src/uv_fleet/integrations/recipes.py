from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from uv_fleet.core.identity import new_operation_id
from uv_fleet.core.capability_registry import recipe_capability
from uv_fleet.core.models.operation import OperationExecution
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.models.target import UvRecipeTarget
from uv_fleet.core.time import utc_now
from uv_fleet.engine.command import CommandCancelledError, run_command
from uv_fleet.engine.errors import OperationCancelledError
from uv_fleet.integrations.recipe_advisories import extract_security_findings
from uv_fleet.integrations.recipe_command import decode_recipe_payload, prepare_recipe_command
from uv_fleet.integrations.recipe_reporting import build_recipe_execution


class UvRecipeRunner:
    """Execute one capability-defined uv recipe; preparation/parsing/reporting have focused owners."""

    def run(
        self,
        repository: Path,
        target: UvRecipeTarget,
        *,
        fleet_run_id: str | None = None,
        operation_id: str | None = None,
        cancel_requested: Callable[[], bool] | None = None,
    ) -> OperationExecution:
        identity = RepositoryIdentity(name=repository.name, path=repository)
        operation_id = operation_id or new_operation_id()
        started_at = utc_now()
        capability = recipe_capability(target.recipe)
        execution_policy = capability.recipe_execution
        assert execution_policy is not None
        with prepare_recipe_command(target) as prepared:
            try:
                result = run_command(
                    *prepared.argv,
                    cwd=repository,
                    timeout=3600.0,
                    cancel_requested=cancel_requested,
                )
            except CommandCancelledError as exc:
                raise OperationCancelledError(str(exc)) from exc
            payload = decode_recipe_payload(execution_policy.structured_json, result.stdout)
            findings = extract_security_findings(payload) if execution_policy.audit_findings else []
            return build_recipe_execution(
                identity=identity,
                operation_id=operation_id,
                fleet_run_id=fleet_run_id,
                started_at=started_at,
                target=target,
                capability=capability,
                argv=prepared.argv,
                result=result,
                payload=payload,
                findings=findings,
            )
