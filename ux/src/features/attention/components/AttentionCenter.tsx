import { useTranslation } from "react-i18next";

import { OperationAction as OperationActionValue, RiskLevel } from "@/api/generated/enums";
import type { FleetAttention, OperationAction } from "@/api/models";
import { StatusBadge } from "@/components/StatusBadge";
import { explanationCopy } from "@/features/repositories/explanations";

interface AttentionCenterProps {
  attention: FleetAttention | null;
  actionsDisabled: boolean;
  onRun: (action: OperationAction, repositoryIds: string[]) => void;
  onHelp?: () => void;
}

function riskTone(risk: string): "danger" | "warning" | "info" | "neutral" {
  if (risk === RiskLevel.HIGH) return "danger";
  if (risk === RiskLevel.MEDIUM) return "warning";
  if (risk === RiskLevel.LOW) return "info";
  return "neutral";
}

export function AttentionCenter({ attention, actionsDisabled, onRun, onHelp }: AttentionCenterProps) {
  const { t } = useTranslation();
  if (!attention) return null;
  const groups = attention.groups ?? [];

  return (
    <section className="panel attention-panel" id="attention-center" aria-label={t("attention.title")}>
      <div className="section-heading">
        <div>
          <span className="eyebrow">{t("attention.eyebrow")}</span>
          <h2>{t("attention.title")}</h2>
          <p>{t("attention.description")}</p>
        </div>
        <div className="attention-health">
          <strong>{attention.healthy ?? 0}</strong><span>{t("attention.healthy")}</span>
          <strong>{attention.action_required ?? 0}</strong><span>{t("attention.actionRequired")}</span>
        </div>
      </div>

      {groups.length === 0 ? (
        <div className="attention-clear"><strong>{t("attention.clearTitle")}</strong><span>{t("attention.clearMessage")}</span></div>
      ) : (
        <div className="attention-groups">
          {groups.map((group) => {
            const repositories = group.repositories ?? [];
            const copy = explanationCopy(t, group.reason_code);
            const repositoryIds = repositories.map((item) => item.repository.repository_id);
            return (
              <article className="attention-group" key={group.reason_code}>
                <div className="attention-group-heading">
                  <div>
                    <StatusBadge label={group.risk} tone={riskTone(group.risk)} />
                    <strong>{copy.what}</strong>
                    <small>{t("attention.repositoryCount", { count: repositories.length })}</small>
                  </div>
                  <button
                    className="button button--secondary"
                    type="button"
                    disabled={actionsDisabled}
                    onClick={() => onRun(OperationActionValue.INIT, repositoryIds)}
                  >
                    {t("attention.recheck")}
                  </button>
                </div>
                <div className="issue-guidance"><div><span>{t("attention.whatHappened")}</span><p>{copy.reason}</p></div><div><span>{t("attention.whatItMeans")}</span><p>{copy.impact}</p></div><div><span>{t("attention.whatToDo")}</span><p>{copy.nextAction}</p></div></div>
                {onHelp ? <button className="text-button" type="button" onClick={onHelp}>{t("attention.help")}</button> : null}
                <div className="attention-repositories">
                  {repositories.map((item) => (
                    <span key={item.repository.repository_id} title={item.repository.path}>{item.repository.name}</span>
                  ))}
                </div>
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}
