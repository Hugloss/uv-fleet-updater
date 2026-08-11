from __future__ import annotations

import argparse

from uv_fleet.application import ApplicationRuntime
from uv_fleet.cli_runtime_observability import run_observability_command
from uv_fleet.cli_runtime_operations import run_operation_command
from uv_fleet.cli_runtime_recovery import run_recovery_command
from uv_fleet.cli_runtime_state import run_state_command


def run_stateful_command(runtime: ApplicationRuntime, args: argparse.Namespace) -> int:
    for handler in (
        run_operation_command,
        run_state_command,
        run_recovery_command,
        run_observability_command,
    ):
        result = handler(runtime, args)
        if result is not None:
            return result
    return -1
