import { useState } from "react";
import { useTranslation } from "react-i18next";

import { OperationAction as OperationActionValue, ReadinessState } from "@/domain/api/generated/enums";
import type { DependencyCampaignPreview, DependencyTarget, OperationAction } from "@/domain/api/models";
import { StatusBadge } from "@/components/common/StatusBadge";

interface DependencyCampaignProps {
  preview: DependencyCampaignPreview | null;
  loading: boolean;
  actionsDisabled: boolean;
  onPreview: (packageName: string) => void;
  onRun: (action: OperationAction, target: DependencyTarget, repositoryIds: string[]) => void;
}

export function DependencyCampaign({ preview, loading, actionsDisabled, onPreview, onRun }: DependencyCampaignProps) {
  const { t } = useTranslation();
  const [packageName, setPackageName] = useState(preview?.target.package ?? "");
  const repositories = preview?.repositories ?? [];
  const readyIds = repositories
    .filter((item) => item.readiness_state === ReadinessState.READY)
    .map((item) => item.repository.repository_id);
  const safeIds = repositories
    .filter((item) => item.safe_for_update)
    .map((item) => item.repository.repository_id);

  return (
    <section className="panel campaign-panel" aria-label={t("campaign.title")}>
      <div className="section-heading">
        <div>
          <span className="eyebrow">{t("campaign.eyebrow")}</span>
          <h2>{t("campaign.title")}</h2>
          <p>{t("campaign.description")}</p>
        </div>
      </div>
      <form className="campaign-form" onSubmit={(event) => { event.preventDefault(); if (packageName.trim()) onPreview(packageName.trim()); }}>
        <input value={packageName} onChange={(event) => setPackageName(event.target.value)} placeholder={t("campaign.placeholder")} />
        <button className="button button--secondary" type="submit" disabled={loading || !packageName.trim()}>{loading ? t("campaign.loading") : t("campaign.inspect")}</button>
      </form>

      {preview ? (
        <div className="campaign-result">
          <div className="campaign-metrics">
            <span><strong>{preview.affected ?? 0}</strong>{t("campaign.affected")}</span>
            <span><strong>{preview.ready ?? 0}</strong>{t("campaign.ready")}</span>
            <span><strong>{preview.blocked ?? 0}</strong>{t("campaign.blocked")}</span>
            <span><strong>{preview.safe_for_update ?? 0}</strong>{t("campaign.safe")}</span>
          </div>
          <div className="campaign-actions">
            <button
              className="button button--secondary"
              type="button"
              disabled={actionsDisabled || readyIds.length === 0}
              onClick={() => onRun(OperationActionValue.PLAN, preview.target, readyIds)}
            >{t("campaign.plan", { count: readyIds.length })}</button>
            <button
              className="button button--primary"
              type="button"
              disabled={actionsDisabled || safeIds.length === 0}
              onClick={() => onRun(OperationActionValue.UPDATE, preview.target, safeIds)}
            >{t("campaign.update", { count: safeIds.length })}</button>
          </div>
          <div className="campaign-repositories">
            {repositories.map((item) => (
              <div className="campaign-repository" key={item.repository.repository_id}>
                <div><strong>{item.repository.name}</strong><small>{(item.current_versions ?? []).join(", ") || t("campaign.unknownVersion")}</small></div>
                <div>
                  <StatusBadge label={item.dependency_kind} tone="neutral" />
                  <StatusBadge label={item.readiness_state} tone={item.readiness_state === ReadinessState.READY ? "success" : "warning"} />
                  {item.plan_verdict ? <StatusBadge label={item.plan_verdict} tone={item.safe_for_update ? "success" : "danger"} /> : null}
                </div>
              </div>
            ))}
          </div>
        </div>
      ) : null}
    </section>
  );
}
