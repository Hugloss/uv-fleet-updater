from __future__ import annotations

import argparse
from pathlib import Path

from uv_fleet import __version__
from uv_fleet.core.capability_model import CapabilityRunnerKind
from uv_fleet.core.models.capability import CapabilityTargetKind
from uv_fleet.core.vocabulary import CommandSafety, OperationAction
from uv_fleet.runtime.exclusions import DEFAULT_REASON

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

    _add_developer_commands(subparsers)
    return parser


def _add_developer_commands(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    dev = subparsers.add_parser("dev", help="Contributor debugging helpers")
    dev_subparsers = dev.add_subparsers(dest="dev_command")
    explain_run = dev_subparsers.add_parser("explain-run", help="Trace one durable fleet run")
    explain_run.add_argument("fleet_run_id")
    
    architecture = dev_subparsers.add_parser("architecture", help="Inspect executable architecture rules")
    architecture.add_argument("architecture_action", nargs="?", choices=("report", "list", "explain"), default="report")
    architecture.add_argument("rule_id", nargs="?")
    
    capability = dev_subparsers.add_parser("capability", help="Trace or scaffold the capability golden path")
    capability_subparsers = capability.add_subparsers(dest="capability_action")
    capability_show = capability_subparsers.add_parser("show", help="Show every owner for one registered capability")
    capability_show.add_argument("capability_id")
    capability_scaffold = capability_subparsers.add_parser("scaffold", help="Generate a capability implementation packet")
    capability_scaffold.add_argument("--id", required=True, dest="capability_id")
    capability_scaffold.add_argument("--action", required=True, choices=[action.value for action in OperationAction])
    capability_scaffold.add_argument("--runner", required=True, choices=[kind.value for kind in CapabilityRunnerKind])
    capability_scaffold.add_argument(
        "--target-kind",
        default=CapabilityTargetKind.NONE.value,
        choices=[kind.value for kind in CapabilityTargetKind],
    )
    capability_scaffold.add_argument("--label", required=True)
    capability_scaffold.add_argument("--description", required=True)
    capability_scaffold.add_argument(
        "--safety",
        required=True,
        choices=[item.value for item in CommandSafety],
        help="Explicit repository/environment effect class; never inferred.",
    )
    capability_scaffold.add_argument("--output", type=Path)
    
    dev_subparsers.add_parser(
        "direct-attempts",
        help="List unresolved direct-operation effects that require inspection",
    )
    acknowledge = dev_subparsers.add_parser(
        "acknowledge-attempt",
        help="Acknowledge one inspected outcome-unknown direct attempt",
    )
    acknowledge.add_argument("operation_id")
    acknowledge.add_argument("--note", default="Inspected manually")
    reconcile = dev_subparsers.add_parser(
        "reconcile-attempt",
        help="Re-run evidence-based reconciliation for one uncertain direct attempt",
    )
    reconcile.add_argument("operation_id")
    invariants = dev_subparsers.add_parser(
        "invariants",
        help="Audit cross-store invariants or print an explicit repair plan",
    )
    invariants.add_argument("invariant_action", nargs="?", choices=("check", "repair-plan"), default="check")
    
    projection_profile = dev_subparsers.add_parser(
        "projection-profile",
        help="Measure cold verified and warm cached Journal reads",
    )
    projection_profile.add_argument("--samples", type=int, default=5)
