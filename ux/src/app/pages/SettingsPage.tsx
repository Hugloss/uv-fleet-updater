import { useState } from "react";
import { useTranslation } from "react-i18next";

import { useMutationBusy } from "@/app/ApiClientProvider";
import { AppDiagnosticsPanel } from "@/app/diagnostics/AppDiagnosticsPanel";
import { useFleetRunRevision, useFleetRunStatus } from "@/app/FleetRunProvider";
import { LanguageSwitcher } from "@/app/LanguageSwitcher";
import type { ExperienceMode } from "@/app/preferences";
import { ReadStateNotice } from "@/app/reads/ReadStateNotice";
import { ErrorBanner } from "@/components/common/ErrorBanner";
import { PageHeading } from "@/components/common/PageHeading";
import { useFleetSnapshot } from "@/features/fleet/FleetFeature";
import { LocationManager, useLocations } from "@/features/locations/LocationsFeature";
import { SnapshotProvenance } from "@/features/overview/OverviewFeature";
import { PrivacyNotice, usePrivacyStatus } from "@/features/privacy/PrivacyFeature";
import { SystemHealthPanel, useSystemHealth } from "@/features/system-health/SystemHealthFeature";

function NotificationSetting() {
  const { t } = useTranslation();
  const [permission, setPermission] = useState<NotificationPermission | "unsupported">(
    () => typeof Notification === "undefined" ? "unsupported" : Notification.permission,
  );
  const request = async () => {
    if (typeof Notification !== "undefined") setPermission(await Notification.requestPermission());
  };
  return <div className="setting-row"><div><strong>{t("settings.notifications.title")}</strong><p>{t("settings.notifications.description")}</p></div><div><span className="setting-value">{t(`settings.notifications.status.${permission}`)}</span>{permission === "default" ? <button className="button button--secondary" type="button" onClick={() => void request()}>{t("settings.notifications.enable")}</button> : null}</div></div>;
}

export function SettingsPage({ experience, refreshToken, onExperienceChange }: { experience: ExperienceMode; refreshToken: number; onExperienceChange: (mode: ExperienceMode) => void }) {
  const { t } = useTranslation();
  const runRevision = useFleetRunRevision();
  const runStatus = useFleetRunStatus();
  const mutationBusy = useMutationBusy();
  const health = useSystemHealth(refreshToken);
  const privacy = usePrivacyStatus(refreshToken);
  const locations = useLocations(refreshToken);
  const fleet = useFleetSnapshot(refreshToken + runRevision);
  const [advancedOpen, setAdvancedOpen] = useState(experience === "advanced");
  const blockingError = [health.resource, privacy.resource, locations.resource, fleet.resource]
    .find((resource) => resource.status === "read-error")?.failure?.message ?? runStatus.error;
  const locationValues = locations.resource.data?.locations ?? [];

  return <main className="page page--settings"><PageHeading eyebrow={t("settings.eyebrow")} title={t("settings.title")} description={t("settings.description")} />
    {blockingError ? <ErrorBanner message={blockingError} /> : null}
    <ReadStateNotice resource={locations.resource} onRefresh={() => void locations.refresh()} />
    <section className="panel settings-section"><div className="section-heading"><div><h2>{t("settings.general.title")}</h2><p>{t("settings.general.description")}</p></div></div><div className="setting-row"><div><strong>{t("settings.language.title")}</strong><p>{t("settings.language.description")}</p></div><LanguageSwitcher /></div><div className="setting-row"><div><strong>{t("settings.experience.title")}</strong><p>{t("settings.experience.description")}</p></div><div className="segmented-control"><button className={experience === "standard" ? "segmented-control__item segmented-control__item--active" : "segmented-control__item"} type="button" onClick={() => onExperienceChange("standard")}>{t("settings.experience.standard")}</button><button className={experience === "advanced" ? "segmented-control__item segmented-control__item--active" : "segmented-control__item"} type="button" onClick={() => onExperienceChange("advanced")}>{t("settings.experience.advanced")}</button></div></div><NotificationSetting /></section>
    <LocationManager locations={locationValues} actionsDisabled={runStatus.activeRun !== null || mutationBusy} />
    <section className="panel advanced-settings"><button className="advanced-toggle" type="button" aria-expanded={advancedOpen} onClick={() => setAdvancedOpen((value) => !value)}><div><span className="eyebrow">{t("settings.advanced.eyebrow")}</span><strong>{t("settings.advanced.title")}</strong><small>{t("settings.advanced.description")}</small></div><span>{advancedOpen ? "−" : "+"}</span></button>{advancedOpen ? <div className="advanced-settings__content"><SystemHealthPanel health={health.resource.data} /><PrivacyNotice privacy={privacy.resource.data} /><SnapshotProvenance fleet={fleet.resource.data} /><AppDiagnosticsPanel /><div className="notice notice--scope"><strong>{t("settings.advanced.databaseTitle")}</strong><p>{t("settings.advanced.databaseMessage")}</p></div></div> : null}</section>
  </main>;
}
