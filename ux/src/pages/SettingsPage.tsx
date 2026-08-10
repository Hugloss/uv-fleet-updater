import { useState } from "react";
import { useTranslation } from "react-i18next";

import { LanguageSwitcher } from "@/components/LanguageSwitcher";
import { LocationManager } from "@/features/locations/components/LocationManager";
import { SnapshotProvenance } from "@/features/overview/components/SnapshotProvenance";
import type { OverviewData } from "@/features/overview/hooks/useOverviewData";
import { PrivacyNotice } from "@/features/privacy/components/PrivacyNotice";
import { SystemHealthPanel } from "@/features/system-health/components/SystemHealthPanel";
import type { ExperienceMode } from "@/preferences/storage";

function NotificationSetting() {
  const { t } = useTranslation();
  const [permission, setPermission] = useState<NotificationPermission | "unsupported">(() => typeof Notification === "undefined" ? "unsupported" : Notification.permission);
  const request = async () => { if (typeof Notification !== "undefined") setPermission(await Notification.requestPermission()); };
  return <div className="setting-row"><div><strong>{t("settings.notifications.title")}</strong><p>{t("settings.notifications.description")}</p></div><div><span className="setting-value">{t(`settings.notifications.status.${permission}`)}</span>{permission === "default" ? <button className="button button--secondary" type="button" onClick={() => void request()}>{t("settings.notifications.enable")}</button> : null}</div></div>;
}

export function SettingsPage({ state, experience, onExperienceChange }: { state: OverviewData; experience: ExperienceMode; onExperienceChange: (mode: ExperienceMode) => void }) {
  const { t } = useTranslation();
  const [advancedOpen, setAdvancedOpen] = useState(experience === "advanced");
  return <main className="page page--settings"><header className="page-heading"><div><span className="eyebrow">{t("settings.eyebrow")}</span><h1>{t("settings.title")}</h1><p>{t("settings.description")}</p></div></header>
    <section className="panel settings-section"><div className="section-heading"><div><h2>{t("settings.general.title")}</h2><p>{t("settings.general.description")}</p></div></div><div className="setting-row"><div><strong>{t("settings.language.title")}</strong><p>{t("settings.language.description")}</p></div><LanguageSwitcher /></div><div className="setting-row"><div><strong>{t("settings.experience.title")}</strong><p>{t("settings.experience.description")}</p></div><div className="segmented-control"><button className={experience === "standard" ? "segmented-control__item segmented-control__item--active" : "segmented-control__item"} type="button" onClick={() => onExperienceChange("standard")}>{t("settings.experience.standard")}</button><button className={experience === "advanced" ? "segmented-control__item segmented-control__item--active" : "segmented-control__item"} type="button" onClick={() => onExperienceChange("advanced")}>{t("settings.experience.advanced")}</button></div></div><NotificationSetting /></section>
    <LocationManager locations={state.locations} actionsDisabled={state.activeRun !== null} onChanged={state.locationsChanged} />
    <section className="panel advanced-settings"><button className="advanced-toggle" type="button" aria-expanded={advancedOpen} onClick={() => setAdvancedOpen((value) => !value)}><div><span className="eyebrow">{t("settings.advanced.eyebrow")}</span><strong>{t("settings.advanced.title")}</strong><small>{t("settings.advanced.description")}</small></div><span>{advancedOpen ? "−" : "+"}</span></button>{advancedOpen ? <div className="advanced-settings__content"><SystemHealthPanel health={state.health} /><PrivacyNotice privacy={state.privacy} /><SnapshotProvenance fleet={state.fleet} /><div className="notice notice--scope"><strong>{t("settings.advanced.databaseTitle")}</strong><p>{t("settings.advanced.databaseMessage")}</p></div></div> : null}</section>
  </main>;
}
