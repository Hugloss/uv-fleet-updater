from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PYTHON_ROOT = ROOT / "src" / "uv_fleet"
UX_ROOT = ROOT / "ux" / "src"


@dataclass(frozen=True, slots=True)
class Violation:
    path: Path
    message: str
