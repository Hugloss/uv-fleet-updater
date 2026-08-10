import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";

import type { AppPage } from "@/app/navigation";
import { LanguageSwitcher } from "@/components/LanguageSwitcher";
import type { ExperienceMode } from "@/preferences/storage";

interface Props {
  page: AppPage;
  experience: ExperienceMode;
  onNavigate: (page: AppPage) => void;
  onRefresh: () => void;
  children: ReactNode;
}

const STANDARD_NAV: AppPage[] = ["fleet", "history", "tools", "settings", "help"];

export function AppShell({ page, experience, onNavigate, onRefresh, children }: Props) {
  const { t } = useTranslation();
  return (
    <div className="app-shell">
      <header className="app-bar">
        <button className="brand-button" type="button" onClick={() => onNavigate("fleet")}>
          <span className="brand-mark">UV</span>
          <span><strong>UV Fleet</strong><small>{t("shell.localApp")}</small></span>
        </button>
        <nav className="app-nav" aria-label={t("shell.navigation")}>
          {STANDARD_NAV.map((item) => (
            <button
              className={item === page ? "app-nav__item app-nav__item--active" : "app-nav__item"}
              key={item}
              type="button"
              onClick={() => onNavigate(item)}
            >
              {t(`shell.pages.${item}`)}
            </button>
          ))}
        </nav>
        <div className="app-bar__actions">
          {experience === "advanced" ? <span className="mode-pill">{t("settings.experience.advanced")}</span> : null}
          <LanguageSwitcher />
          <button className="button button--secondary button--compact" type="button" onClick={onRefresh}>{t("app.refresh")}</button>
        </div>
      </header>
      <div className="app-content">{children}</div>
    </div>
  );
}
