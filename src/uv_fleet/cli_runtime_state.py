from __future__ import annotations

import argparse

from uv_fleet.application import ApplicationRuntime
from uv_fleet.core.errors import FleetDomainError
from uv_fleet.core.vocabulary import SystemHealthStatus


def run_state_command(runtime: ApplicationRuntime, args: argparse.Namespace) -> int | None:
    if args.command == "doctor":
        health = runtime.system_health.inspect()
        for tool in health.tools:
            version = f" ({tool.version})" if tool.version else ""
            print(f"{tool.name:<8} {tool.status}{version}")
        proof = health.runtime_safety
        print(f"runtime  {proof.status} effects_allowed={str(proof.effects_allowed).lower()}")
        for finding in proof.findings:
            print(f"  invariant {finding.code}: {finding.message}")
        for failure in health.background_failures:
            print(f"  background {failure.code} stage={failure.stage.value}: {failure.message}")
        return 0 if health.status is SystemHealthStatus.READY else 2
    if args.command not in {"exclude", "include", "excluded"}:
        return None
    state = runtime.state
    if args.command == "exclude":
        try:
            record = state.exclude(args.repository, args.reason)
        except FleetDomainError as exc:
            print(str(exc))
            return 2
        print(f"EXCLUDED  {record['path']}")
        print(f"Reason:    {record['reason']}")
        return 0
    if args.command == "include":
        try:
            removed = state.include(args.repository)
        except FleetDomainError as exc:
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
