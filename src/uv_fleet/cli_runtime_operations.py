from __future__ import annotations

import argparse

from uv_fleet.application import ApplicationRuntime
from uv_fleet.core.errors import FleetDomainError
from uv_fleet.core.projections.explanation import explain_operation
from uv_fleet.core.vocabulary import OperationAction


def run_operation_command(runtime: ApplicationRuntime, args: argparse.Namespace) -> int | None:
    if args.command != "run":
        return None
    repository = args.repository.expanduser().resolve()
    try:
        result = runtime.capability_executor.run_direct(repository, OperationAction(args.action))
    except FleetDomainError as exc:
        print(str(exc))
        return 2
    if args.as_json:
        print(result.report.model_dump_json(indent=2))
        return 0 if result.returncode == 0 else result.returncode
    report = result.report
    print(f"Repository: {report.repository.name}")
    print(f"Repository ID: {report.repository.repository_id}")
    print(f"Operation ID: {report.provenance.operation_id}")
    if report.provenance.fleet_run_id is not None:
        print(f"Fleet Run ID: {report.provenance.fleet_run_id}")
    print(f"Action: {report.action.value}")
    print(f"Execution Status: {report.execution_status}")
    explanation = explain_operation(report)
    print(f"Repository Verdict: {report.repository_verdict}")
    print(f"Phase: {explanation.phase}")
    print(f"Reason Code: {explanation.reason_code}")
    print(f"Risk: {explanation.risk}")
    if explanation.auto_fix_action is not None:
        print(f"Auto Fix: {explanation.auto_fix_action}")
    if report.diagnostic is not None:
        print(f"Diagnostic: {report.diagnostic.detail}")
    return 0 if result.returncode == 0 else result.returncode
