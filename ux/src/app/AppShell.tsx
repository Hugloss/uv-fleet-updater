import { type ReactNode, useEffect } from "react";
import { useTranslation } from "react-i18next";

import { useMutationFeedbackState } from "@/app/ApiClientProvider";
import { MutationFeedback } from "@/app/mutations/MutationFeedback";
import type { AppPage } from "@/app/navigation";
import { LanguageSwitcher } from "@/app/LanguageSwitcher";
import type { ExperienceMode } from "@/app/preferences";

interface Props {
  page: AppPage;
  experience: ExperienceMode;
  onNavigate: (page: AppPage) => void;
  onRefresh: () => void;
  children: ReactNode;
}

const STANDARD_NAV: AppPage[] = ["fleet", "history", "recovery", "tools", "settings", "help"];

export function AppShell({ page, experience, onNavigate, onRefresh, children }: Props) {
  const { t } = useTranslation();
  const { result: mutationResult, clear: clearMutationFeedback } = useMutationFeedbackState();
  useEffect(() => clearMutationFeedback(), [clearMutationFeedback, page]);
  return (
    <div className="app-shell">
      <header className="app-bar">
        <button className="brand-button" type="button" onClick={() => onNavigate("fleet")}>
          <span className="brand-mark" aria-hidden="true">UV</span>
          <span><strong>UV Fleet</strong><small>{t("shell.localApp")}</small></span>
        </button>
        <nav className="app-nav" aria-label={t("shell.navigation")}>
          {STANDARD_NAV.map((item) => (
            <button
              className={item === page ? "app-nav__item app-nav__item--active" : "app-nav__item"}
              key={item}
              type="button"
              aria-current={item === page ? "page" : undefined}
              onClick={() => onNavigate(item)}
            >
              {t(`shell.pages.${item}`)}
            </button>
          ))}
        </nav>
        <div className="app-bar__actions">
          {experience === "advanced" ? <span className="mode-pill">{t("settings.experience.advanced")}</span> : null}
          <LanguageSwitcher />
          <button className="icon-button" type="button" onClick={onRefresh} aria-label={t("app.refresh")} title={t("app.refresh")}>
            <span aria-hidden="true">↻</span>
          </button>
        </div>
      </header>
      <div className="app-content">
        <div className="shell-feedback"><MutationFeedback result={mutationResult} onRefresh={onRefresh} /></div>
        {children}
      </div>
    </div>
  );
}
