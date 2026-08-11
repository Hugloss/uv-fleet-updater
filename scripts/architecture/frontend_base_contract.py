from __future__ import annotations

import json
import re

from architecture.common import UX_ROOT, Violation

IMPORT_RE = re.compile(r"from\s+[\"'](@/[^\"']+)[\"']")
FORBIDDEN_BROWSER_APIS = (
    "sessionStorage",
    "indexedDB",
    "document.cookie",
    "cookieStore",
    "navigator.sendBeacon",
)
ABSOLUTE_URL_RE = re.compile(r"https?://", re.IGNORECASE)


def check_frontend_boundaries() -> list[Violation]:
    violations: list[Violation] = []
    relative_import = re.compile(r"(?:from\s+|import\s*)[\"'](\.\.?/[^\"']+)[\"']")
    for path in UX_ROOT.rglob("*"):
        if path.suffix not in {".ts", ".tsx"} or "generated" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        relative = path.relative_to(UX_ROOT)
        layer = relative.parts[0] if relative.parts else ""
        imports = IMPORT_RE.findall(text)
        if path.name in {"index.ts", "index.tsx"}:
            violations.append(Violation(path, "barrel index files are forbidden; import an explicit file"))
        if re.search(r"\bany\b", text):
            violations.append(Violation(path, "TypeScript `any` is forbidden; use an explicit strict type or unknown"))
        if relative_import.search(text):
            violations.append(Violation(path, "relative source imports are forbidden; use the @/ alias"))
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("export function use") and "):" not in stripped:
                violations.append(Violation(path, "exported hooks must declare an explicit minimal return contract"))
        for module in imports:
            if layer == "components" and module.startswith(("@/app/", "@/domain/", "@/features/")):
                violations.append(Violation(path, f"common UI primitives must not import business/application module {module}"))
            if layer == "domain" and module.startswith(("@/app/", "@/components/", "@/features/", "@/i18n/")):
                violations.append(Violation(path, f"domain must remain framework/UI agnostic; forbidden import {module}"))
            if layer == "features" and module.startswith("@/app/") and module not in {
                "@/app/ApiClientProvider",
                "@/app/reads/useReadResource",
            }:
                violations.append(Violation(path, f"features may depend on app only through approved API/read infrastructure, not {module}"))
            if module.startswith("@/features/"):
                target_parts = module.removeprefix("@/features/").split("/")
                current_feature = relative.parts[1] if layer == "features" and len(relative.parts) > 1 else None
                target_feature = target_parts[0] if target_parts else None
                external = layer != "features" or current_feature != target_feature
                if external and (len(target_parts) < 2 or not target_parts[-1].endswith("Feature")):
                    violations.append(Violation(path, f"feature internals are private; import the feature root instead of {module}"))
        if layer == "domain" and re.search(r'from\s+["\'](?:react|react-dom|react-i18next|i18next)["\']', text):
            violations.append(Violation(path, "domain must not import React or translation frameworks"))
        if layer == "features" and "/hooks/" in path.as_posix():
            if re.search(r"export function use\w*(?:Controller|Manager)\b", text):
                violations.append(Violation(path, "controller/manager hooks are forbidden; compose focused hooks in components"))
            for module in imports:
                if "/hooks/" in module:
                    violations.append(Violation(path, f"feature hooks must not aggregate other hooks: {module}"))
    return violations


def check_frontend_local_only() -> list[Violation]:
    violations: list[Violation] = []
    for path in UX_ROOT.rglob("*"):
        if path.suffix not in {".ts", ".tsx"} or "generated" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        relative = path.relative_to(UX_ROOT)
        for token in FORBIDDEN_BROWSER_APIS:
            if token in text:
                violations.append(Violation(path, f"unsupported browser persistence/telemetry token is forbidden: {token}"))
        if "localStorage" in text and relative.as_posix() != "app/preferences.ts":
            violations.append(Violation(path, "localStorage is allowed only through src/app/preferences.ts for harmless local UI preferences"))
        if ABSOLUTE_URL_RE.search(text):
            violations.append(Violation(path, "frontend source must not contain external http/https URLs"))
        if relative.as_posix() != "app/api/httpTransport.ts" and re.search(r"\bfetch\s*\(", text):
            violations.append(Violation(path, "raw frontend network calls are allowed only in app/api/httpTransport.ts"))
    return violations


def _flattened_translation_keys(value: object, prefix: str = "") -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    flattened: dict[str, str] = {}
    for raw_key, raw_value in value.items():
        if not isinstance(raw_key, str):
            continue
        key = f"{prefix}.{raw_key}" if prefix else raw_key
        if isinstance(raw_value, dict):
            flattened.update(_flattened_translation_keys(raw_value, key))
        elif isinstance(raw_value, str):
            flattened[key] = raw_value
    return flattened


def check_i18n_resources() -> list[Violation]:
    violations: list[Violation] = []
    locale_root = UX_ROOT / "i18n" / "locales"
    resources: dict[str, dict[str, str]] = {}
    for language in ("en", "sv"):
        path = locale_root / language / "translation.json"
        if not path.exists():
            violations.append(Violation(path, f"missing required {language} translation resource"))
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            violations.append(Violation(path, f"invalid translation JSON: {exc}"))
            continue
        resources[language] = _flattened_translation_keys(payload)
        for key, text in resources[language].items():
            if not text.strip():
                violations.append(Violation(path, f"translation {key!r} must not be empty"))
    if "en" in resources and "sv" in resources:
        for key in sorted(resources["en"].keys() - resources["sv"].keys()):
            violations.append(Violation(locale_root / "sv" / "translation.json", f"missing key also present in English: {key}"))
        for key in sorted(resources["sv"].keys() - resources["en"].keys()):
            violations.append(Violation(locale_root / "en" / "translation.json", f"missing key also present in Swedish: {key}"))
    return violations


def check_frontend_state_vocabulary() -> list[Violation]:
    from uv_fleet.core.models.explanation import ReasonCode
    from uv_fleet.core.vocabulary import (
        ExecutionStatus,
        FleetRunEventType,
        FleetRunOutcome,
        FleetRunStatus,
        FleetScope,
        OperationAction,
        ReadinessState,
        ResultFreshness,
        SystemHealthStatus,
        ToolHealthReason,
        ToolStatus,
        Verdict,
    )

    vocabularies = (
        ExecutionStatus,
        FleetRunEventType,
        FleetRunOutcome,
        FleetRunStatus,
        FleetScope,
        OperationAction,
        ReadinessState,
        ReasonCode,
        ResultFreshness,
        SystemHealthStatus,
        ToolHealthReason,
        ToolStatus,
        Verdict,
    )
    values = {str(member.value) for vocabulary in vocabularies for member in vocabulary}
    quoted = re.compile(r'(["\'])([^"\']+)\1')
    violations: list[Violation] = []
    for path in UX_ROOT.rglob("*"):
        if path.suffix not in {".ts", ".tsx"}:
            continue
        if "generated" in path.parts or "i18n" in path.parts or path.name.endswith((".test.ts", ".test.tsx")):
            continue
        source = path.read_text(encoding="utf-8")
        for match in quoted.finditer(source):
            if match.group(2) == "status" and re.search(r"role\s*=\s*$", source[max(0, match.start() - 12):match.start()]):
                continue
            if match.group(2) in values:
                violations.append(Violation(path, f"raw machine-state literal {match.group(2)!r} is forbidden; import it from domain/api/generated/enums"))
    return violations
