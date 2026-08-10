from __future__ import annotations

import json
import re
from pathlib import Path

from architecture.common import ROOT, UX_ROOT, Violation


GENERIC_UTILITY_NAMES = {"utils", "util", "helpers", "helper", "common", "misc", "shared"}
UTILITY_SCOPE_MAX_LINES = 140
UTILITY_SCOPE_MAX_EXPORTS = 6
WRITE_METHODS = (
    "createWorkflow",
    "updateWorkflow",
    "deleteWorkflow",
    "startWorkflow",
    "startFleetRun",
    "cancelFleetRun",
    "excludeRepository",
    "includeRepository",
    "addLocation",
    "removeLocation",
)


def check_frontend_governance_contract() -> list[Violation]:
    violations: list[Violation] = []
    violations.extend(_check_utility_ownership())
    violations.extend(_check_executable_guards())
    violations.extend(_check_mutation_contract())
    violations.extend(_check_diagnostic_ownership())
    violations.extend(_check_ux_design_system())
    violations.extend(_check_reliability_quality_systems())
    violations.extend(_check_deterministic_read_systems())
    return violations


def _check_utility_ownership() -> list[Violation]:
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


def _check_executable_guards() -> list[Violation]:
    violations: list[Violation] = []
    package_path = ROOT / "ux" / "package.json"
    package = json.loads(package_path.read_text(encoding="utf-8"))
    scripts = package.get("scripts", {})
    dev_dependencies = package.get("devDependencies", {})
    required_scripts = {
        "architecture:dependencies": "depcruise",
        "deadcode": "knip",
        "architecture": "architecture:dependencies",
        "check": "architecture",
    }
    for name, token in required_scripts.items():
        value = scripts.get(name, "")
        if token not in value:
            violations.append(Violation(package_path, f"npm script {name!r} must execute {token!r}"))
    for dependency in ("dependency-cruiser", "knip"):
        if dependency not in dev_dependencies:
            violations.append(Violation(package_path, f"{dependency} must be installed as an executable architecture guard"))
    for name in ("eslint.config.mjs", ".dependency-cruiser.cjs", "knip.json"):
        path = ROOT / "ux" / name
        if not path.exists():
            violations.append(Violation(path, "required executable frontend architecture guard is missing"))
    return violations


def _check_mutation_contract() -> list[Violation]:
    violations: list[Violation] = []
    api_client = UX_ROOT / "domain" / "api" / "ApiClient.ts"
    api_text = api_client.read_text(encoding="utf-8")
    for method in WRITE_METHODS:
        signature = re.search(rf"\b{method}\([^;]+;", api_text)
        if signature is None or "WriteCommandResult<" not in signature.group(0):
            violations.append(Violation(api_client, f"write method {method} must return WriteCommandResult<T>"))

    for path in (UX_ROOT / "features").rglob("hooks/*.ts"):
        text = path.read_text(encoding="utf-8")
        if not any(f"client.{method}(" in text for method in WRITE_METHODS):
            continue
        if re.search(r"\btry\s*\{", text):
            violations.append(Violation(path, "mutation hooks must consume WriteCommandResult instead of owning try/catch"))
    return violations


def _check_diagnostic_ownership() -> list[Violation]:
    violations: list[Violation] = []
    required = (
        UX_ROOT / "app" / "diagnostics" / "appDiagnosticStore.ts",
        UX_ROOT / "app" / "diagnostics" / "diagnosticRedaction.ts",
    )
    for path in required:
        if not path.exists():
            violations.append(Violation(path, "single-source session diagnostic ownership module is missing"))

    allowed_recorders = {
        UX_ROOT / "app" / "createApiClient.ts",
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


def _check_ux_design_system() -> list[Violation]:
    violations: list[Violation] = []
    theme = UX_ROOT / "app" / "theme" / "themeTokens.ts"
    responsive = UX_ROOT / "styles" / "responsive.css"
    main = UX_ROOT / "main.tsx"
    package_path = ROOT / "ux" / "package.json"
    required_paths = (theme, responsive, UX_ROOT / "styles" / "accessibility.css")
    for path in required_paths:
        if not path.exists():
            violations.append(Violation(path, "required UX design-system owner is missing"))

    aggregate_styles = {"base.css", "styles.css", "utilities.css", "components.css", "common.css"}
    raw_color = re.compile(r"(?<![\w-])(?:#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\()")
    style_root = UX_ROOT / "styles"
    if style_root.exists():
        for path in style_root.glob("*.css"):
            if path.name in aggregate_styles:
                violations.append(Violation(path, "aggregate stylesheets are forbidden; split CSS by narrow UX ownership"))
            text = path.read_text(encoding="utf-8")
            if raw_color.search(text):
                violations.append(Violation(path, "raw colors are forbidden in CSS; consume semantic variables from themeTokens.ts"))

    if main.exists():
        main_text = main.read_text(encoding="utf-8")
        for token in (
            '@/app/theme/themeTokens',
            '@/styles/responsive.css',
            '@/styles/accessibility.css',
        ):
            if token not in main_text:
                violations.append(Violation(main, f"UX bootstrap must load design-system owner {token!r}"))
        if "applyThemeTokens(document.documentElement)" not in main_text:
            violations.append(Violation(main, "theme tokens must be applied before React renders"))

    package = json.loads(package_path.read_text(encoding="utf-8"))
    scripts = package.get("scripts", {})
    if "ux:budget" not in scripts or "check_css_budget.py" not in scripts.get("ux:budget", ""):
        violations.append(Violation(package_path, "UX CSS budget must be an executable npm script"))
    if "ux:budget" not in scripts.get("check", ""):
        violations.append(Violation(package_path, "frontend check must fail when the UX CSS budget is exceeded"))

    budget = ROOT / "scripts" / "check_css_budget.py"
    if not budget.exists():
        violations.append(Violation(budget, "CSS production budget guard is missing"))
    return violations



def _check_reliability_quality_systems() -> list[Violation]:
    violations: list[Violation] = []
    controller = UX_ROOT / "domain" / "concurrency" / "MutationController.ts"
    controller_text = controller.read_text(encoding="utf-8") if controller.exists() else ""
    for token in ("MutationToken", "setIdentity(", "invalidate(", "isCurrent(", "MutationSupersededError"):
        if token not in controller_text:
            violations.append(Violation(controller, f"token-based action admission controller must implement {token!r}"))

    provider = UX_ROOT / "app" / "ApiClientProvider.tsx"
    provider_text = provider.read_text(encoding="utf-8") if provider.exists() else ""
    for token in ("useMutationIdentity", "useSetMutationIdentity", "mutationController?: MutationController", "client?: ApiClient"):
        if token not in provider_text:
            violations.append(Violation(provider, f"API provider must support deterministic action/test boundary {token!r}"))

    required_frontend = (
        UX_ROOT / "testing" / "InMemoryApiClient.ts",
        UX_ROOT / "testing" / "renderServiceFreeApp.tsx",
        UX_ROOT / "app" / "App.service-free.test.tsx",
        UX_ROOT / "app" / "errors" / "AppErrorBoundary.tsx",
        UX_ROOT / "app" / "errors" / "ComponentErrorBoundary.tsx",
    )
    for path in required_frontend:
        if not path.exists():
            violations.append(Violation(path, "required service-free testing/error-recovery owner is missing"))

    quality_floors = ROOT / "quality-floors.json"
    quality_script = ROOT / "scripts" / "check_quality_ratchet.py"
    i18n_script = ROOT / "ux" / "check-i18n-keys.mjs"
    for path in (quality_floors, quality_script, i18n_script):
        if not path.exists():
            violations.append(Violation(path, "required executable reliability/quality guard is missing"))

    package_path = ROOT / "ux" / "package.json"
    package = json.loads(package_path.read_text(encoding="utf-8"))
    scripts = package.get("scripts", {})
    required_scripts = {
        "test:coverage": "--coverage",
        "quality:check": "check_quality_ratchet.py",
        "quality:raise": "check_quality_ratchet.py",
        "quality:floor-guard": "check_quality_ratchet.py",
        "i18n:parity": "check-i18n-keys.mjs",
        "i18n:check": "i18n:parity",
    }
    for name, token in required_scripts.items():
        if token not in scripts.get(name, ""):
            violations.append(Violation(package_path, f"npm script {name!r} must execute {token!r}"))
    for token in ("test:coverage", "quality:check", "quality:floor-guard"):
        if token not in scripts.get("check", ""):
            violations.append(Violation(package_path, f"frontend check must include hard quality gate {token!r}"))
    return violations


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


def _check_deterministic_read_systems() -> list[Violation]:
    violations: list[Violation] = []
    required = (
        UX_ROOT / "domain" / "concurrency" / "ReadController.ts",
        UX_ROOT / "domain" / "reads" / "ReadResource.ts",
        UX_ROOT / "domain" / "reads" / "readInvalidation.ts",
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
