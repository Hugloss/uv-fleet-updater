import { useState } from "react";
import { useTranslation } from "react-i18next";

import { OperationAction, ReadinessState } from "@/domain/api/generated/enums";
import type { DependencyGroupCampaignPreview, DependencyGroupTarget, OperationAction as OperationActionType } from "@/domain/api/models";
import { StatusBadge } from "@/components/common/StatusBadge";

interface Props {
  preview: DependencyGroupCampaignPreview | null;
  loading: boolean;
  actionsDisabled: boolean;
  onPreview: (group: string) => void;
  onRun: (action: OperationActionType, target: DependencyGroupTarget, repositoryIds: string[]) => void;
}

export function DependencyGroupCampaign({ preview, loading, actionsDisabled, onPreview, onRun }: Props) {
  const { t } = useTranslation();
  const [group, setGroup] = useState(preview?.target.group ?? "dev");
  const rows = preview?.repositories ?? [];
  const readyIds = rows.filter((row) => row.readiness_state === ReadinessState.READY).map((row) => row.repository.repository_id);
  const safeIds = rows.filter((row) => row.safe_for_update).map((row) => row.repository.repository_id);
  return <section className="panel campaign-panel" aria-label={t("groupCampaign.title")}>
    <div className="section-heading"><div><span className="eyebrow">{t("groupCampaign.eyebrow")}</span><h2>{t("groupCampaign.title")}</h2><p>{t("groupCampaign.description")}</p></div></div>
    <form className="campaign-form" onSubmit={(event) => { event.preventDefault(); if (group.trim()) onPreview(group.trim()); }}>
      <input value={group} onChange={(event) => setGroup(event.target.value)} placeholder="dev" />
      <button className="button button--secondary" type="submit" disabled={loading || !group.trim()}>{loading ? t("common.loading") : t("groupCampaign.inspect")}</button>
    </form>
    {preview ? <div className="campaign-result">
      <div className="campaign-metrics"><span><strong>{preview.affected}</strong>{t("groupCampaign.affected")}</span><span><strong>{preview.ready}</strong>{t("campaign.ready")}</span><span><strong>{preview.safe_for_update}</strong>{t("campaign.safe")}</span></div>
      <div className="campaign-actions"><button className="button button--secondary" type="button" disabled={actionsDisabled || readyIds.length === 0} onClick={() => onRun(OperationAction.PLAN, preview.target, readyIds)}>{t("groupCampaign.plan", { count: readyIds.length })}</button><button className="button button--primary" type="button" disabled={actionsDisabled || safeIds.length === 0} onClick={() => onRun(OperationAction.UPDATE, preview.target, safeIds)}>{t("groupCampaign.update", { count: safeIds.length })}</button></div>
      <div className="campaign-repositories">{rows.map((row) => <div className="campaign-repository" key={row.repository.repository_id}><div><strong>{row.repository.name}</strong><small>{(row.packages ?? []).join(", ")}</small></div><StatusBadge label={row.readiness_state} tone={row.readiness_state === ReadinessState.READY ? "success" : "warning"} /></div>)}</div>
    </div> : null}
  </section>;
}
