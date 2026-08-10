import sys
import threading
import time
from pathlib import Path

import pytest

from uv_fleet.integrations.commands import CommandCancelledError, run_command


def test_run_command_supports_working_directory_and_environment(tmp_path: Path) -> None:
    result = run_command(
        sys.executable,
        "-c",
        "import os, pathlib; print(pathlib.Path.cwd().name, os.environ['UV_FLEET_TEST'])",
        cwd=tmp_path,
        env={"UV_FLEET_TEST": "ready"},
    )

    assert result.returncode == 0
    assert result.stdout == f"{tmp_path.name} ready"


def test_run_command_terminates_process_group_on_cancellation() -> None:
    cancelled = threading.Event()
    timer = threading.Timer(0.2, cancelled.set)
    timer.start()
    started = time.monotonic()
    try:
        with pytest.raises(CommandCancelledError, match="cancelled"):
            run_command(
                sys.executable,
                "-c",
                "import subprocess,time; subprocess.Popen(['sleep','10']); time.sleep(10)",
                timeout=20,
                cancel_requested=cancelled.is_set,
            )
    finally:
        timer.cancel()
    assert time.monotonic() - started < 3
