from __future__ import annotations

import re

from architecture.common import UX_ROOT, Violation

GENERIC_UTILITY_NAMES = {"utils", "util", "helpers", "helper", "common", "misc", "shared"}
UTILITY_SCOPE_MAX_LINES = 140
UTILITY_SCOPE_MAX_EXPORTS = 6

def check_frontend_utility_ownership() -> list[Violation]:
    violations: list[Violation] = []
    export_pattern = re.compile(r"^\s*export\s+(?:async\s+)?(?:function|class|const|let|type|interface)\b", re.MULTILINE)
    for path in UX_ROOT.rglob("*"):
        if path.suffix not in {".ts", ".tsx"} or "generated" in path.parts:
            continue
        stem = path.stem.lower()
        if stem in GENERIC_UTILITY_NAMES:
            violations.append(Violation(path, "aggregate utility filenames are forbidden; name the narrow owner responsibility"))
            continue
        if not stem.endswith(("util", "utils", "helper", "helpers")):
            continue
        text = path.read_text(encoding="utf-8")
        lines = len(text.splitlines())
        exports = len(export_pattern.findall(text))
        if lines > UTILITY_SCOPE_MAX_LINES or exports > UTILITY_SCOPE_MAX_EXPORTS:
            violations.append(
                Violation(
                    path,
                    f"helper-like module exceeds narrow scope ({lines} lines, {exports} exports); split by responsibility",
                )
            )
    return violations


