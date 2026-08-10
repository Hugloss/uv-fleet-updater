from __future__ import annotations

import ast

from architecture.common import PYTHON_ROOT, ROOT, UX_ROOT, Violation


def _generic_boundary_failures(path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    failures: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call) and isinstance(node.exc.func, ast.Name):
            if node.exc.func.id in {"ValueError", "KeyError", "RuntimeError"}:
                failures.append(f"raises generic {node.exc.func.id}")
        if isinstance(node, ast.ExceptHandler) and isinstance(node.type, ast.Name):
            if node.type.id in {"ValueError", "KeyError", "RuntimeError"}:
                failures.append(f"catches generic {node.type.id}")
    return failures


def check_extended_hardening_contract() -> list[Violation]:
    violations: list[Violation] = []

    errors = PYTHON_ROOT / "core" / "errors.py"
    errors_text = errors.read_text(encoding="utf-8")
    for token in (
        "class InvalidRequest", "class RepositoryNotManaged", "class FilesystemBrowseError",
        "class WorkflowNotFound", "class WorkflowExecutionActive", "class JournalCorruption",
        "class DatabaseSchemaMismatch", "class StateMetadataMissing",
    ):
        if token not in errors_text:
            violations.append(Violation(errors, f"typed service/API failure contract missing {token!r}"))

    for root in (PYTHON_ROOT / "api" / "routes", PYTHON_ROOT / "services"):
        for path in root.rglob("*.py"):
            for failure in _generic_boundary_failures(path):
                violations.append(Violation(path, f"service/API semantics must use FleetDomainError subclasses; {failure}"))
            if root.name == "routes" and "HTTPException" in path.read_text(encoding="utf-8"):
                violations.append(Violation(path, "routes must delegate expected failures to the central domain-error mapper"))

    database = PYTHON_ROOT / "runtime" / "database.py"
    database_text = database.read_text(encoding="utf-8")
    journal = PYTHON_ROOT / "runtime" / "journal.py"
    journal_text = journal.read_text(encoding="utf-8")
    codec = PYTHON_ROOT / "runtime" / "journal_codec.py"
    codec_text = codec.read_text(encoding="utf-8")
    for token in ("previous_hash TEXT NOT NULL", "fact_hash TEXT NOT NULL UNIQUE", "PRAGMA synchronous = FULL"):
        if token not in database_text:
            violations.append(Violation(database, f"journal durability/integrity schema missing {token!r}"))
    for token in ("GENESIS_HASH", "hashlib.sha256", "expected_previous_hash", "JournalCorruption"):
        if token not in codec_text:
            violations.append(Violation(codec, f"journal hash-chain verifier missing {token!r}"))
    for token in ("JournalFactCodec.hash_fact", "JournalFactCodec.decode", "expected_previous_hash"):
        if token not in journal_text:
            violations.append(Violation(journal, f"journal writer/read verifier missing {token!r}"))

    lease_contract = PYTHON_ROOT / "runtime" / "execution" / "lease_contract.py"
    coordinator = PYTHON_ROOT / "runtime" / "execution" / "coordinator.py"
    sqlite_lease = PYTHON_ROOT / "runtime" / "execution" / "sqlite_lease.py"
    contract_text = lease_contract.read_text(encoding="utf-8")
    coordinator_text = coordinator.read_text(encoding="utf-8")
    lease_text = sqlite_lease.read_text(encoding="utf-8")
    if "sqlite3" in contract_text or "sqlite3" in coordinator_text:
        violations.append(Violation(lease_contract, "execution lease contract/coordinator must remain SQLite-agnostic"))
    for token in ("class ExecutionLeaseStore(Protocol)", "class LeaseEnvironment(Protocol)"):
        owner = lease_contract if "ExecutionLeaseStore" in token else PYTHON_ROOT / "runtime" / "execution" / "lease_environment.py"
        if token not in owner.read_text(encoding="utf-8"):
            violations.append(Violation(owner, f"testable lease boundary missing {token!r}"))
    for token in ("daemon=False", "thread.join(", "environment: LeaseEnvironment", "policy: LeasePolicy"):
        if token not in lease_text:
            violations.append(Violation(sqlite_lease, f"managed/testable SQLite lease adapter missing {token!r}"))
    for path in (PYTHON_ROOT / "runtime" / "execution").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for alias in ("ExecutionBusyError", "ExecutionLeaseLostError"):
            if alias in text:
                violations.append(Violation(path, f"legacy execution error alias must not return: {alias}"))

    fleet_context = PYTHON_ROOT / "core" / "projections" / "fleet_context.py"
    projection_context = PYTHON_ROOT / "runtime" / "journal_projection_context.py"
    fleet_projection = PYTHON_ROOT / "services" / "fleet_projection.py"
    for path, tokens in (
        (fleet_context, ("class FleetProjectionContext", "latest_runs_by_action", "source_operations")),
        (projection_context, ("def current_actions(", "for entry in reversed(timeline)")),
        (fleet_projection, ("journal.current_actions(", "_FLEET_STATE_ACTIONS")),
    ):
        text = path.read_text(encoding="utf-8")
        for token in tokens:
            if token not in text:
                violations.append(Violation(path, f"single-cut projection optimization missing {token!r}"))

    correlation = PYTHON_ROOT / "api" / "correlation.py"
    api_errors = PYTHON_ROOT / "api" / "errors.py"
    diagnostics = UX_ROOT / "app" / "diagnostics" / "appDiagnosticStore.ts"
    client = UX_ROOT / "app" / "createApiClient.ts"
    for path, tokens in (
        (correlation, ("RequestCorrelationMiddleware", "x-request-id")),
        (api_errors, ("request_id: str | None", "request_id=request_id(request)")),
        (diagnostics, ("requestId", "causalityRevision", "scope")),
        (client, ("payload.request_id", 'response.headers.get("x-request-id")')),
    ):
        text = path.read_text(encoding="utf-8")
        for token in tokens:
            if token not in text:
                violations.append(Violation(path, f"end-to-end diagnostic correlation missing {token!r}"))

    executor = PYTHON_ROOT / "services" / "capability_executor.py"
    adapter_port = PYTHON_ROOT / "core" / "ports" / "capability_adapter.py"
    executor_text = executor.read_text(encoding="utf-8")
    if "CapabilityRunnerKind" in executor_text or "runner_kind" in executor_text:
        violations.append(Violation(executor, "CapabilityExecutor must not know runner-family vocabulary"))
    if "self._adapters.resolve(capability)" not in executor_text:
        violations.append(Violation(executor, "CapabilityExecutor must resolve adapters through the typed port"))
    if "class CapabilityAdapterResolver(Protocol)" not in adapter_port.read_text(encoding="utf-8"):
        violations.append(Violation(adapter_port, "typed capability adapter resolver contract is missing"))

    return violations
