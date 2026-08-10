from __future__ import annotations

from uv_fleet.core.errors import CapabilityUnavailable

import json
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from uv_fleet.core.identity import new_operation_id
from uv_fleet.core.capability_model import CapabilityDefinition
from uv_fleet.core.capability_registry import recipe_capability
from uv_fleet.core.vocabulary import ExecutionStatus, FleetScope, OperationAction, Verdict
from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.operation import OperationExecution, OperationReport
from uv_fleet.core.models.provenance import OperationProvenance
from uv_fleet.core.models.recipe import SecurityFinding, UvRecipeResult
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.models.target import UvRecipeTarget
from uv_fleet.engine.errors import OperationCancelledError
from uv_fleet.core.time import utc_now
from uv_fleet.engine.command import CommandCancelledError, run_command

MAX_OUTPUT = 80_000


class UvRecipeRunner:
    def run(
        self,
        repository: Path,
        target: UvRecipeTarget,
        *,
        fleet_run_id: str | None = None,
        cancel_requested: Callable[[], bool] | None = None,
    ) -> OperationExecution:
        identity = RepositoryIdentity(name=repository.name, path=repository)
        operation_id = new_operation_id()
        started_at = utc_now()
        capability = recipe_capability(target.recipe)
        spec = capability
        assert spec.safety is not None
        argv, temporary = self._argv(repository, target)
        try:
            try:
                result = run_command(
                    *argv,
                    cwd=repository,
                    timeout=3600.0,
                    cancel_requested=cancel_requested,
                )
            except CommandCancelledError as exc:
                raise OperationCancelledError(str(exc)) from exc
            execution_policy = capability.recipe_execution
            assert execution_policy is not None
            payload = self._structured(execution_policy.structured_json, result.stdout)
            findings = _audit_findings(payload) if execution_policy.audit_findings else []
            reason, verdict = _semantics(capability, result.returncode, findings)
            recipe_result = _recipe_result(
                target, capability, argv, result.returncode, result.stdout, result.stderr, payload, findings
            )
            report = OperationReport(
                action=OperationAction.RECIPE,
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
                execution_status=(
                    ExecutionStatus.COMPLETED if result.returncode == 0 or findings else ExecutionStatus.FAILED
                ),
                repository_verdict=verdict,
                reason_code=reason,
                scope=FleetScope.INCLUDED,
                recipe=recipe_result,
            )
            return OperationExecution(
                returncode=result.returncode,
                stdout=result.stdout,
                stderr=result.stderr,
                report=report,
            )
        finally:
            if temporary is not None:
                temporary.cleanup()

    @staticmethod
    def _argv(repository: Path, target: UvRecipeTarget) -> tuple[list[str], tempfile.TemporaryDirectory[str] | None]:
        del repository
        capability = recipe_capability(target.recipe)
        execution = capability.recipe_execution
        if execution is None:
            raise CapabilityUnavailable(f"Recipe capability has no execution policy: {capability.capability_id}")
        temporary = tempfile.TemporaryDirectory(prefix="uv-fleet-build-") if execution.temporary_output else None
        values = {"tempdir": temporary.name if temporary is not None else ""}
        argv = [token.format(**values) for token in execution.argv]
        if execution.append_task_argv:
            assert target.task is not None
            argv.extend([target.task, *target.args])
        return argv, temporary

    @staticmethod
    def _structured(enabled: bool, stdout: str) -> dict[str, Any] | list[Any] | None:
        if not enabled or not stdout.strip():
            return None
        try:
            payload = json.loads(stdout)
        except json.JSONDecodeError:
            return None
        return payload if isinstance(payload, (dict, list)) else None


def _recipe_result(
    target: UvRecipeTarget,
    capability: CapabilityDefinition,
    argv: list[str],
    returncode: int,
    stdout: str,
    stderr: str,
    payload: dict[str, Any] | list[Any] | None,
    findings: list[SecurityFinding],
) -> UvRecipeResult:
    spec = capability
    assert spec.safety is not None
    component_count = len(payload.get("components", [])) if spec.produces_sbom and isinstance(payload, dict) else None
    return UvRecipeResult(
        recipe=target.recipe,
        safety=spec.safety,
        argv=argv,
        exit_code=returncode,
        output=(stdout or stderr)[:MAX_OUTPUT],
        findings=findings,
        structured_output=payload,
        sbom_component_count=component_count,
    )


def _semantics(
    capability: CapabilityDefinition,
    returncode: int,
    findings: list[SecurityFinding],
) -> tuple[ReasonCode, Verdict]:
    execution = capability.recipe_execution
    if execution is None:
        raise CapabilityUnavailable(f"Recipe capability has no execution policy: {capability.capability_id}")
    if execution.audit_findings and findings:
        return ReasonCode.VULNERABILITIES_FOUND, Verdict.MANUAL_ACTION_REQUIRED
    if returncode == 0:
        return ReasonCode.READY, Verdict.READY
    return execution.failure_reason, execution.failure_verdict


def _audit_findings(payload: dict[str, Any] | list[Any] | None) -> list[SecurityFinding]:
    """Extract stable advisory essentials while retaining the complete UV JSON payload."""
    if payload is None:
        return []
    found: dict[tuple[str, str | None, str | None], SecurityFinding] = {}

    def walk(node: Any, package: str | None = None, version: str | None = None) -> None:
        if isinstance(node, list):
            for item in node:
                walk(item, package, version)
            return
        if not isinstance(node, dict):
            return
        package_value = node.get("package")
        if isinstance(package_value, dict):
            package = str(package_value.get("name") or package or "") or package
            version = str(package_value.get("version") or version or "") or version
        elif isinstance(package_value, str):
            package = package_value
        if isinstance(node.get("name"), str) and any(k in node for k in ("version", "vulnerabilities", "advisories")):
            package = str(node["name"])
        if isinstance(node.get("version"), str):
            version = str(node["version"])
        advisory_id = node.get("id") or node.get("advisory_id")
        if isinstance(advisory_id, str) and (
            "aliases" in node or "summary" in node or "details" in node or "fixed" in node or "affected" in node
        ):
            aliases = [str(v) for v in node.get("aliases", []) if isinstance(v, str)]
            fixed = _fixed_versions(node)
            key = (advisory_id, package, version)
            found[key] = SecurityFinding(
                advisory_id=advisory_id,
                package=package,
                version=version,
                aliases=aliases,
                fixed_versions=fixed,
                summary=str(node.get("summary")) if node.get("summary") else None,
            )
        for key, value in node.items():
            if key not in {"package", "name", "version"}:
                walk(value, package, version)

    walk(payload)
    return sorted(found.values(), key=lambda item: (item.advisory_id, item.package or ""))


def _fixed_versions(node: dict[str, Any]) -> list[str]:
    values: set[str] = set()
    for key in ("fixed_versions", "fix_versions", "fixed"):
        value = node.get(key)
        if isinstance(value, str):
            values.add(value)
        elif isinstance(value, list):
            values.update(str(item) for item in value if isinstance(item, (str, int, float)))
    affected = node.get("affected")
    if isinstance(affected, list):
        for item in affected:
            if not isinstance(item, dict):
                continue
            for range_item in item.get("ranges", []) if isinstance(item.get("ranges"), list) else []:
                if not isinstance(range_item, dict):
                    continue
                for event in range_item.get("events", []) if isinstance(range_item.get("events"), list) else []:
                    if isinstance(event, dict) and isinstance(event.get("fixed"), str):
                        values.add(event["fixed"])
    return sorted(values)
