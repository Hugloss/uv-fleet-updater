from __future__ import annotations

from architecture.common import UX_ROOT, Violation


def check_frontend_transport_contract() -> list[Violation]:
    violations: list[Violation] = []
    create_client = UX_ROOT / "app" / "createApiClient.ts"
    http_transport = UX_ROOT / "app" / "api" / "httpTransport.ts"
    mutation_transport = UX_ROOT / "app" / "api" / "mutationTransport.ts"
    create_text = create_client.read_text(encoding="utf-8")
    http_text = http_transport.read_text(encoding="utf-8")
    mutation_text = mutation_transport.read_text(encoding="utf-8")
    if "fetch(" not in http_text:
        violations.append(Violation(http_transport, "raw fetch ownership must stay in HTTP transport"))
    for forbidden in ("fetch(", "appDiagnosticStore", "MutationSupersededError", "GET_RETRY_DELAYS"):
        if forbidden in create_text:
            violations.append(Violation(create_client, f"createApiClient maps endpoints only; move {forbidden!r} to transport owners"))
    for token in ("appDiagnosticStore", "MutationSupersededError", "writeCommand"):
        if token not in mutation_text:
            violations.append(Violation(mutation_transport, f"mutation transport owner missing {token!r}"))
    return violations
