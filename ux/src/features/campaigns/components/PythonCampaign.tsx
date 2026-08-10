import { useState } from "react";
import { useTranslation } from "react-i18next";

import { OperationAction, PythonCampaignMode, ReadinessState } from "@/domain/api/generated/enums";
import type { OperationAction as OperationActionType, PythonCampaignPreview, PythonTarget } from "@/domain/api/models";
import { StatusBadge } from "@/components/common/StatusBadge";

interface Props {
  preview: PythonCampaignPreview | null;
  loading: boolean;
  actionsDisabled: boolean;
  onPreview: (version: string, minimumSupported: boolean) => void;
  onRun: (action: OperationActionType, target: PythonTarget, repositoryIds: string[]) => void;
}

export function PythonCampaign({ preview, loading, actionsDisabled, onPreview, onRun }: Props) {
  const { t } = useTranslation();
  const [version, setVersion] = useState(preview?.target.version ?? "3.13");
  const [minimum, setMinimum] = useState(preview?.target.mode === PythonCampaignMode.MINIMUM_SUPPORTED);
  const rows = preview?.repositories ?? [];
  const readyIds = rows.filter((row) => row.readiness_state === ReadinessState.READY && row.automatic_target_eligible).map((row) => row.repository.repository_id);
  const safeIds = rows.filter((row) => row.safe_for_update).map((row) => row.repository.repository_id);

  return <section className="panel campaign-panel" aria-label={t("pythonCampaign.title")}>
    <div className="section-heading"><div><span className="eyebrow">{t("pythonCampaign.eyebrow")}</span><h2>{t("pythonCampaign.title")}</h2><p>{t("pythonCampaign.description")}</p></div></div>
    <form className="campaign-form" onSubmit={(event) => { event.preventDefault(); if (version.trim()) onPreview(version.trim(), minimum); }}>
      <input value={version} onChange={(event) => setVersion(event.target.value)} placeholder="3.13" />
      <label className="inline-check"><input type="checkbox" checked={minimum} onChange={(event) => setMinimum(event.target.checked)} />{t("pythonCampaign.minimum")}</label>
      <button className="button button--secondary" type="submit" disabled={loading || !version.trim()}>{loading ? t("common.loading") : t("pythonCampaign.inspect")}</button>
    </form>
    {preview ? <div className="campaign-result">
      <div className="campaign-metrics"><span><strong>{preview.affected}</strong>{t("pythonCampaign.affected")}</span><span><strong>{preview.ready}</strong>{t("campaign.ready")}</span><span><strong>{preview.safe_for_update}</strong>{t("campaign.safe")}</span>{(preview.review_required ?? 0) > 0 ? <span><strong>{preview.review_required ?? 0}</strong>{t("pythonCampaign.reviewRequired")}</span> : null}</div>
      <div className="campaign-actions">
        <button className="button button--secondary" type="button" disabled={actionsDisabled || readyIds.length === 0} onClick={() => onRun(OperationAction.PLAN, preview.target, readyIds)}>{t("pythonCampaign.plan", { count: readyIds.length })}</button>
        <button className="button button--primary" type="button" disabled={actionsDisabled || safeIds.length === 0} onClick={() => onRun(OperationAction.UPDATE, preview.target, safeIds)}>{t("pythonCampaign.update", { count: safeIds.length })}</button>
      </div>
      <div className="campaign-repositories">{rows.map((row) => <div className="campaign-repository" key={row.repository.repository_id}><div><strong>{row.repository.name}</strong><small>{t("pythonCampaign.current", { pin: row.current_pin ?? "—", requires: row.requires_python ?? "—" })}</small></div>{!row.automatic_target_eligible ? <StatusBadge label={t("pythonCampaign.manualReview")} tone="warning" /> : <StatusBadge label={row.readiness_state} tone={row.readiness_state === ReadinessState.READY ? "success" : "warning"} />}</div>)}</div>
    </div> : null}
  </section>;
}
