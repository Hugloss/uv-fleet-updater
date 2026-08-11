from __future__ import annotations

import json
import re

from architecture.common import ROOT, UX_ROOT, Violation

def check_frontend_ux_contract() -> list[Violation]:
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



