from __future__ import annotations

import argparse
import json
from pathlib import Path

from uv_fleet import __version__
from uv_fleet.core.vocabulary import OperationAction, SystemHealthStatus
from uv_fleet.core.capability_registry import capability_for
from uv_fleet.core.projections.explanation import explain_operation
from uv_fleet.runtime.exclusions import DEFAULT_REASON
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.core.errors import ExecutionBusy
from uv_fleet.runtime.execution import ExecutionCoordinator
from uv_fleet.runtime.journal import Journal
from uv_fleet.runtime.state import LocalState
from uv_fleet.services.capability_executor import CapabilityExecutor
from uv_fleet.services.system_health import SystemHealthService
from uv_fleet.services.developer import architecture_report

DIRECT_ACTIONS = (
    OperationAction.INIT,
    OperationAction.PLAN,
    OperationAction.UPDATE,
    OperationAction.VERIFY,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="uv-fleet", description="UV Fleet local dependency maintenance")
    parser.add_argument("--version", action="version", version=__version__)
    subparsers = parser.add_subparsers(dest="command")

    serve = subparsers.add_parser("serve", help="Start the local FastAPI server")
    serve.add_argument(
        "--host",
        default="127.0.0.1",
        choices=("127.0.0.1", "localhost", "::1"),
        help="Loopback host only; UV Fleet never binds to a public interface.",
    )
    serve.add_argument("--port", type=int, default=8787)

    subparsers.add_parser("doctor", help="Check required and optional local tools")

    run = subparsers.add_parser("run", help="Run one canonical operation directly on one repository")
    run.add_argument("action", choices=[action.value for action in DIRECT_ACTIONS])
    run.add_argument("repository", type=Path, nargs="?", default=Path.cwd())
    run.add_argument("--json", action="store_true", dest="as_json")

    exclude = subparsers.add_parser("exclude", help="Persistently exclude a repository from fleet runs")
    exclude.add_argument("repository", type=Path)
    exclude.add_argument("--reason", default=DEFAULT_REASON)

    include = subparsers.add_parser("include", help="Include a previously excluded repository again")
    include.add_argument("repository", type=Path)

    subparsers.add_parser("excluded", help="List persistently excluded repositories")

    dev = subparsers.add_parser("dev", help="Contributor debugging helpers")
    dev_subparsers = dev.add_subparsers(dest="dev_command")
    explain_run = dev_subparsers.add_parser("explain-run", help="Trace one durable fleet run")
    explain_run.add_argument("fleet_run_id")
    dev_subparsers.add_parser("architecture", help="Print the current write/read paths and removed legacy architecture")
    return parser


def _print_doctor() -> int:
    health = SystemHealthService().inspect()
    for tool in health.tools:
        version = f" ({tool.version})" if tool.version else ""
        print(f"{tool.name:<8} {tool.status}{version}")
    return 0 if health.status is SystemHealthStatus.READY else 2


def _run_operation(args: argparse.Namespace) -> int:
    repository = args.repository.expanduser().resolve()
    database = LocalDatabase()
    journal = Journal(database)
    service = CapabilityExecutor(journal, ExecutionCoordinator.for_database(database))
    try:
        result = service.run_direct(repository, OperationAction(args.action))
    except ExecutionBusy as exc:
        print(str(exc))
        return 2
    if args.as_json:
        print(result.report.model_dump_json(indent=2))
    else:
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


def _manage_exclusions(args: argparse.Namespace) -> int:
    state = LocalState(LocalDatabase())
    if args.command == "exclude":
        try:
            record = state.exclude(args.repository, args.reason)
        except ValueError as exc:
            print(str(exc))
            return 2
        print(f"EXCLUDED  {record['path']}")
        print(f"Reason:    {record['reason']}")
        return 0
    if args.command == "include":
        try:
            removed = state.include(args.repository)
        except ValueError as exc:
            print(str(exc))
            return 2
        print(f"INCLUDED  {args.repository.expanduser().resolve()}")
        return 0 if removed else 1
    records = state.exclusions()
    if not records:
        print("No repositories are excluded.")
        return 0
    print("Excluded repositories")
    for record in records:
        print(f"- {record['path']}  [{record['reason']}]")
    return 0


def _explain_run(args: argparse.Namespace) -> int:
    journal = Journal(LocalDatabase())
    detail = journal.read_view().run_detail(args.fleet_run_id)
    if detail is None:
        print(f"Unknown fleet run: {args.fleet_run_id}")
        return 2
    capability = capability_for(detail.run.action, detail.run.target)
    print(f"Run: {detail.run.fleet_run_id}")
    print(f"Capability: {capability.capability_id}")
    print(f"Action: {detail.run.action.value}")
    print(f"Target: {detail.run.target.model_dump_json() if detail.run.target is not None else 'None'}")
    print(f"Status: {detail.run.status.value}")
    print(f"Progress: {detail.run.progress.completed}/{detail.run.progress.total}")
    print("Lifecycle:")
    batch = journal.run_events(detail.run.fleet_run_id, 0)
    for event in batch.events:
        suffix = f" repository={event.repository_id}" if event.repository_id else ""
        if event.operation_id:
            suffix += f" operation={event.operation_id}"
        print(f"  {event.sequence:>3}  {event.event_type.value}{suffix}")
    print("Operations:")
    if not detail.operations:
        print("  none committed")
    for report in detail.operations:
        print(
            f"  {report.repository.name}: {report.repository_verdict.value} "
            f"({report.reason_code.value}) operation={report.provenance.operation_id}"
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "serve":
        import uvicorn

        uvicorn.run("uv_fleet.api.app:app", host=args.host, port=args.port, reload=False)
        return 0
    if args.command == "doctor":
        return _print_doctor()
    if args.command == "run":
        return _run_operation(args)
    if args.command in {"exclude", "include", "excluded"}:
        return _manage_exclusions(args)
    if args.command == "dev" and args.dev_command == "explain-run":
        return _explain_run(args)
    if args.command == "dev" and args.dev_command == "architecture":
        print(architecture_report())
        return 0
    build_parser().print_help()
    return 0
