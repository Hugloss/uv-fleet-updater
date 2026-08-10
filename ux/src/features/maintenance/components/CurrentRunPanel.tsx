import { useTranslation } from "react-i18next";

import { FleetRunStatus, Verdict } from "@/domain/api/generated/enums";
import type { FleetRunDetail, FleetRunState } from "@/domain/api/models";
import { StatusBadge } from "@/components/common/StatusBadge";
import { actionKey, verdictKey, verdictTone } from "@/domain/presentation/operations";

interface Props {
  run: FleetRunState | null;
  detail: FleetRunDetail | null;
  onCancel: () => void;
  onInspect: () => void;
}

export function CurrentRunPanel({ run, detail, onCancel, onInspect }: Props) {
  const { t } = useTranslation();
  if (!run && !detail) return null;
  const state = run ?? detail?.run ?? null;
  if (!state) return null;
  const completed = new Map((detail?.operations ?? []).map((report) => [report.repository.repository_id, report]));
  const percent = state.progress.total === 0 ? 0 : Math.round((state.progress.completed / state.progress.total) * 100);
  return <section className="panel current-run-panel" aria-label={t("currentRun.title")}>
    <div className="section-heading"><div><span className="eyebrow">{t("currentRun.eyebrow")}</span><h2>{run ? t("currentRun.title") : t("currentRun.latestTitle")}</h2><p>{t(actionKey(state.action))} · {state.progress.completed} / {state.progress.total}</p></div><div className="current-run-actions">{detail ? <button className="button button--secondary" type="button" onClick={onInspect}>{t("currentRun.inspect")}</button> : null}{run ? <button className="button button--secondary" type="button" disabled={state.status === FleetRunStatus.CANCELLING} onClick={onCancel}>{state.status === FleetRunStatus.CANCELLING ? t("operations.cancelling") : t("operations.cancel")}</button> : null}</div></div>
    <div className="progress-track" aria-label={t("currentRun.progress")}><span style={{ width: `${percent}%` }} /></div>
    <div className="current-run-list">
      {state.targets.map((target) => {
        const report = completed.get(target.repository_id);
        return <div className="current-run-row" key={target.repository_id}><div><strong>{target.name}</strong><small>{target.path}</small></div>{report ? <StatusBadge label={t(verdictKey(report.repository_verdict ?? Verdict.UNKNOWN))} tone={verdictTone(report.repository_verdict ?? Verdict.UNKNOWN)} /> : <StatusBadge label={run ? t("currentRun.waiting") : t("history.notCompleted")} tone="neutral" />}</div>;
      })}
    </div>
  </section>;
}
