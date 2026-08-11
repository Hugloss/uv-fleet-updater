from __future__ import annotations

import re

from architecture.common import UX_ROOT, Violation

READ_METHODS = (
    "health",
    "privacy",
    "fleet",
    "capabilities",
    "fleetRunHistory",
    "fleetRunDetail",
    "dependencyCampaign",
    "pythonCampaign",
    "dependencyGroupCampaign",
    "workflows",
    "dailyHealthTemplate",
    "fleetCommands",
    "fleetSecurity",
    "fleetSbom",
    "adoptUvPreview",
    "fleetRunEvents",
    "locations",
    "browse",
)


def check_frontend_read_contract() -> list[Violation]:
    violations: list[Violation] = []
    required = (
        UX_ROOT / "domain" / "concurrency" / "ReadController.ts",
        UX_ROOT / "domain" / "reads" / "ReadResource.ts",
        UX_ROOT / "domain" / "reads" / "readInvalidation.ts",
        UX_ROOT / "domain" / "reads" / "readResources.ts",
        UX_ROOT / "app" / "reads" / "useReadResource.ts",
        UX_ROOT / "app" / "bootstrap" / "AppBootstrapProvider.tsx",
        UX_ROOT / "testing" / "InMemoryApiClient.ts",
        UX_ROOT / "domain" / "concurrency" / "ReadController.test.ts",
    )
    for path in required:
        if not path.exists():
            violations.append(Violation(path, "deterministic read-state owner is missing"))

    controller = UX_ROOT / "domain" / "concurrency" / "ReadController.ts"
    controller_text = controller.read_text(encoding="utf-8") if controller.exists() else ""
    for token in ("ReadToken", "AbortController", "setIdentity(", "invalidate(", "isCurrent(", "superseded"):
        if token not in controller_text:
            violations.append(Violation(controller, f"read admission controller must implement {token!r}"))

    generation = UX_ROOT / "domain" / "concurrency" / "ConcurrencyGeneration.ts"
    causality = UX_ROOT / "domain" / "concurrency" / "CausalityClock.ts"
    mutation = UX_ROOT / "domain" / "concurrency" / "MutationController.ts"
    for path in (generation, causality):
        if not path.exists():
            violations.append(Violation(path, "cross-boundary concurrency primitive is missing"))
    mutation_text = mutation.read_text(encoding="utf-8") if mutation.exists() else ""
    for path, text in ((controller, controller_text), (mutation, mutation_text)):
        for token in ("ConcurrencyGeneration", "CausalityClock"):
            if token not in text:
                violations.append(Violation(path, f"read/write controllers must share only the narrow {token} primitive"))
    if "MutationController" in controller_text or "ReadController" in mutation_text:
        violations.append(Violation(controller, "read and mutation controllers must remain separate public concurrency semantics"))


    resources = UX_ROOT / "domain" / "reads" / "readResources.ts"
    resources_text = resources.read_text(encoding="utf-8") if resources.exists() else ""
    for token in ("export type ReadResource", "READ_RESOURCES", "MUTATION_RESOURCES", "resourcesInvalidatedByMutation", "readScopesForResources"):
        if token not in resources_text:
            violations.append(Violation(resources, f"resource-based read invalidation missing {token!r}"))
    invalidation = UX_ROOT / "domain" / "reads" / "readInvalidation.ts"
    invalidation_text = invalidation.read_text(encoding="utf-8") if invalidation.exists() else ""
    if "readScopesForResources(resourcesInvalidatedByMutation(scope))" not in invalidation_text:
        violations.append(Violation(invalidation, "mutations must invalidate canonical resources, not own a direct mutation-to-read-scope graph"))

    write_result = UX_ROOT / "domain" / "mutations" / "WriteCommandResult.ts"
    write_text = write_result.read_text(encoding="utf-8") if write_result.exists() else ""
    if "causalityRevision" not in write_text:
        violations.append(Violation(write_result, "accepted writes must publish a causal revision"))
    resource = UX_ROOT / "domain" / "reads" / "ReadResource.ts"
    resource_text = resource.read_text(encoding="utf-8") if resource.exists() else ""
    if "causalityRevision" not in resource_text:
        violations.append(Violation(resource, "read resources must retain the causal revision they were accepted under"))
    provider = UX_ROOT / "app" / "ApiClientProvider.tsx"
    provider_text = provider.read_text(encoding="utf-8") if provider.exists() else ""
    for token in ("share one causality clock", "invalidateMany(readScopesInvalidatedByMutation(scope), result.causalityRevision)"):
        if token not in provider_text:
            violations.append(Violation(provider, f"write/read invalidation must enforce causal ordering via {token!r}"))

    api_client = UX_ROOT / "domain" / "api" / "ApiClient.ts"
    api_text = api_client.read_text(encoding="utf-8") if api_client.exists() else ""
    if "ReadRequestOptions" not in api_text or "signal?: AbortSignal" not in api_text:
        violations.append(Violation(api_client, "read transport contract must carry AbortSignal through ReadRequestOptions"))
    for method in READ_METHODS:
        signature = re.search(rf"\b{method}\([^;]+;", api_text)
        if signature is None or "ReadRequestOptions" not in signature.group(0):
            violations.append(Violation(api_client, f"read method {method} must accept ReadRequestOptions"))

    for path in (UX_ROOT / "features").rglob("hooks/*.ts"):
        text = path.read_text(encoding="utf-8")
        uses_read = any(f"client.{method}(" in text for method in READ_METHODS)
        if not uses_read:
            continue
        if "useReadResource(" not in text:
            violations.append(Violation(path, "feature reads must use the canonical useReadResource lifecycle"))
        if re.search(r"\btry\s*\{|\.then\s*\(|\.catch\s*\(", text):
            violations.append(Violation(path, "feature hooks must not own read try/catch or promise-chain lifecycle"))
        if re.search(r"\bsetLoading\s*\(|\bsetInterval\s*\(|\bsetTimeout\s*\(", text):
            violations.append(Violation(path, "feature hooks must not own loading or polling orchestration"))

    service_test = UX_ROOT / "app" / "App.service-free.test.tsx"
    service_text = service_test.read_text(encoding="utf-8") if service_test.exists() else ""
    for token in ("queueFleetRead", "queueFleetFailure", "finishes later", "previously confirmed"):
        if token not in service_text:
            violations.append(Violation(service_test, f"service-free race/stale coverage must include {token!r}"))
    return violations
