from __future__ import annotations

import os
import shutil
import signal
import subprocess
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

POLL_INTERVAL_SECONDS = 0.1
TERMINATION_GRACE_SECONDS = 1.0


@dataclass(frozen=True, slots=True)
class CommandResult:
    returncode: int
    stdout: str
    stderr: str
    argv: tuple[str, ...] = ()
    duration_ms: int = 0


class CommandCancelledError(RuntimeError):
    pass


def executable(name: str) -> str | None:
    return shutil.which(name)


def run_command(
    *args: str,
    timeout: float | None = 10.0,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
    cancel_requested: Callable[[], bool] | None = None,
) -> CommandResult:
    argv: Sequence[str] = args
    process = subprocess.Popen(
        argv,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        cwd=cwd,
        env=env,
        start_new_session=os.name != "nt",
        creationflags=(
            subprocess.CREATE_NEW_PROCESS_GROUP  # type: ignore[attr-defined]
            if os.name == "nt"
            else 0
        ),
    )
    started = time.monotonic()
    try:
        while True:
            if cancel_requested is not None and cancel_requested():
                _terminate_process_group(process)
                raise CommandCancelledError(f"Command cancelled: {' '.join(args)}")
            remaining = None if timeout is None else timeout - (time.monotonic() - started)
            if remaining is not None and remaining <= 0:
                _terminate_process_group(process)
                raise subprocess.TimeoutExpired(args, timeout)
            wait = POLL_INTERVAL_SECONDS if remaining is None else min(POLL_INTERVAL_SECONDS, remaining)
            try:
                stdout, stderr = process.communicate(timeout=wait)
            except subprocess.TimeoutExpired:
                continue
            return CommandResult(
                argv=tuple(args),
                returncode=process.returncode,
                stdout=stdout.rstrip(),
                stderr=stderr.rstrip(),
                duration_ms=int((time.monotonic() - started) * 1000),
            )
    except BaseException:
        _terminate_process_group(process)
        raise


def _terminate_process_group(process: subprocess.Popen[str]) -> None:
    if process.poll() is not None:
        return
    if os.name != "nt":
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            return
    else:
        process.terminate()
    try:
        process.communicate(timeout=TERMINATION_GRACE_SECONDS)
        return
    except subprocess.TimeoutExpired:
        pass
    if os.name != "nt":
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            return
    else:
        process.kill()
    process.communicate()
