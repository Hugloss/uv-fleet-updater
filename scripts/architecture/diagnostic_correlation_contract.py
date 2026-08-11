from __future__ import annotations

from architecture.common import PYTHON_ROOT, UX_ROOT, Violation


def check_diagnostic_correlation_contract() -> list[Violation]:
    violations: list[Violation] = []
    targets = (
        (PYTHON_ROOT / "api" / "correlation.py", ("RequestCorrelationMiddleware", "x-request-id")),
        (PYTHON_ROOT / "api" / "errors.py", ("request_id: str | None", "request_id=request_id(request)")),
        (UX_ROOT / "app" / "diagnostics" / "appDiagnosticStore.ts", ("requestId", "causalityRevision", "scope")),
        (UX_ROOT / "app" / "api" / "httpTransport.ts", ("payload.request_id", 'response.headers.get("x-request-id")')),
    )
    for path, tokens in targets:
        text = path.read_text(encoding="utf-8")
        for token in tokens:
            if token not in text:
                violations.append(Violation(path, f"end-to-end diagnostic correlation missing {token!r}"))
    return violations
