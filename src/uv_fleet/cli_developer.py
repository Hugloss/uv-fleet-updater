from __future__ import annotations

import argparse

from uv_fleet.core.capability_model import CapabilityRunnerKind
from uv_fleet.core.errors import FleetDomainError
from uv_fleet.core.models.capability import CapabilityTargetKind
from uv_fleet.core.vocabulary import CommandSafety, OperationAction
from uv_fleet.services.architecture_rules import architecture_rule_report, architecture_rules_report
from uv_fleet.services.capability_developer import CapabilityScaffoldRequest, describe_capability, scaffold_capability
from uv_fleet.services.developer import architecture_report


def run_state_free_developer_command(args: argparse.Namespace) -> int | None:
    if args.command != "dev":
        return None
    if args.dev_command == "architecture":
        return _architecture_command(args)
    if args.dev_command != "capability":
        return None
    return _capability_command(args)


def _architecture_command(args: argparse.Namespace) -> int:
    if args.architecture_action == "list":
        print(architecture_rules_report())
        return 0
    if args.architecture_action == "explain":
        if args.rule_id is None:
            print("architecture explain requires a rule ID")
            return 2
        try:
            print(architecture_rule_report(args.rule_id))
        except FleetDomainError as exc:
            print(str(exc))
            return 2
        return 0
    print(architecture_report())
    return 0


def _capability_command(args: argparse.Namespace) -> int:
    if args.capability_action == "show":
        try:
            print(describe_capability(args.capability_id))
        except FleetDomainError as exc:
            print(str(exc))
            return 2
        return 0
    packet = scaffold_capability(
        CapabilityScaffoldRequest(
            capability_id=args.capability_id,
            action=OperationAction(args.action),
            runner_kind=CapabilityRunnerKind(args.runner),
            label=args.label,
            description=args.description,
            target_kind=CapabilityTargetKind(args.target_kind),
            safety=CommandSafety(args.safety),
        )
    )
    if args.output is None:
        print(packet.render())
    else:
        paths = packet.write(args.output.expanduser().resolve())
        print("Capability scaffold written:")
        for path in paths:
            print(f"- {path}")
    return 0
