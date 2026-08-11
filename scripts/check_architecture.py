#!/usr/bin/env python3
from __future__ import annotations

import sys

from architecture.check_registry import registered_checks
from architecture.common import ROOT


def main() -> int:
    failures = [
        (rule, violation)
        for rule, check in registered_checks()
        for violation in check()
    ]
    if not failures:
        print("Architecture checks passed")
        return 0
    print("Architecture checks failed:", file=sys.stderr)
    for rule, violation in failures:
        path = violation.path.relative_to(ROOT)
        print(f"  {rule.rule_id} — {rule.title}", file=sys.stderr)
        print(f"    {path}: {violation.message}", file=sys.stderr)
        print(f"    Fix: {rule.remediation}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
