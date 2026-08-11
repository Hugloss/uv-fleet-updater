from __future__ import annotations

import json

from architecture.common import ROOT, UX_ROOT, Violation

def check_frontend_reliability_contract() -> list[Violation]:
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


