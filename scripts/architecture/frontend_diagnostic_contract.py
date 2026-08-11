from __future__ import annotations

from architecture.common import UX_ROOT, Violation

def check_frontend_diagnostic_contract() -> list[Violation]:
    violations: list[Violation] = []
    required = (
        UX_ROOT / "app" / "diagnostics" / "appDiagnosticStore.ts",
        UX_ROOT / "app" / "diagnostics" / "diagnosticRedaction.ts",
    )
    for path in required:
        if not path.exists():
            violations.append(Violation(path, "single-source session diagnostic ownership module is missing"))

    allowed_recorders = {
        UX_ROOT / "app" / "api" / "mutationTransport.ts",
        UX_ROOT / "app" / "diagnostics" / "appDiagnosticStore.ts",
        UX_ROOT / "app" / "errors" / "AppErrorBoundary.tsx",
        UX_ROOT / "app" / "errors" / "ComponentErrorBoundary.tsx",
        UX_ROOT / "app" / "reads" / "recordReadFailure.ts",
    }
    for path in UX_ROOT.rglob("*"):
        if path.suffix not in {".ts", ".tsx"} or path.name.endswith((".test.ts", ".test.tsx")):
            continue
        text = path.read_text(encoding="utf-8")
        if "appDiagnosticStore.record(" in text and path not in allowed_recorders:
            violations.append(Violation(path, "handled diagnostics must be recorded only at the canonical API boundary"))
    return violations


