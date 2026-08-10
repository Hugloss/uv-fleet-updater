from pathlib import Path

from uv_fleet.integrations.commands import run_command


def repository_root(path: Path) -> Path | None:
    result = run_command("git", "-C", str(path), "rev-parse", "--show-toplevel")
    if result.returncode != 0 or not result.stdout:
        return None
    return Path(result.stdout).resolve()


def branch(path: Path) -> str | None:
    result = run_command("git", "-C", str(path), "branch", "--show-current")
    return result.stdout or None


def is_clean(path: Path) -> bool:
    result = run_command("git", "-C", str(path), "status", "--porcelain")
    return result.returncode == 0 and not result.stdout
