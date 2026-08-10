import { useTranslation } from "react-i18next";

import {
  FleetRunStatus as FleetRunStatusValue,
  OperationAction as OperationActionValue,
} from "@/api/generated/enums";
import type {
  OperationTarget,
  FleetRunDetail,
  FleetRunState,
  FleetSummary,
  OperationAction,
  ReviewPreparation,
} from "@/api/models";
import { StatusBadge } from "@/components/StatusBadge";
import { actionLabel, outcomeLabel, outcomeTone, requiresReadyInit } from "@/features/operations/presentation";

interface FleetActionsProps {
  summary: FleetSummary | null;
  activeRun: FleetRunState | null;
  latestRuns: FleetRunDetail[];
  reviewPreparation: ReviewPreparation | null;
  onRun: (action: OperationAction, options?: { target?: OperationTarget | null; repositoryIds?: string[] }) => void;
  onCancel: () => void;
}

const PRIMARY_ACTIONS: OperationAction[] = [
  OperationActionValue.INIT,
  OperationActionValue.PLAN,
  OperationActionValue.UPDATE,
  OperationActionValue.VERIFY,
];

export function FleetActions({ summary, activeRun, latestRuns, reviewPreparation, onRun, onCancel }: FleetActionsProps) {
  const { t } = useTranslation();
  const included = summary?.included ?? 0;
  const ready = summary?.ready_for_update ?? 0;
  const stale = summary?.stale ?? 0;
  const activeAction = activeRun?.action ?? null;
  const reviewableIds = (reviewPreparation?.repositories ?? []).map((repository) => repository.repository_id) ?? [];

  return (
    <section className="panel operation-panel" aria-label={t("operations.title")}>
      <div className="section-heading">
        <div>
          <span className="eyebrow">{t("operations.eyebrow")}</span>
          <h2>{t("operations.title")}</h2>
          <p>{t("operations.description")}</p>
        </div>
      </div>
      <div className="operation-actions">
        {PRIMARY_ACTIONS.map((action) => (
          <button
            className={action === OperationActionValue.UPDATE ? "button button--primary" : "button button--secondary"}
            disabled={
              included === 0 ||
              activeRun !== null ||
              (requiresReadyInit(action) && ready !== included)
            }
            key={action}
            type="button"
            onClick={() => onRun(action)}
          >
            {activeAction === action
              ? t("operations.running", { action: actionLabel(t, action) })
              : actionLabel(t, action)}
          </button>
        ))}
      </div>
      {reviewableIds.length > 0 ? (
        <div className="review-preparation-callout">
          <div><strong>{t("review.readyTitle", { count: reviewableIds.length })}</strong><small>{t("review.readyMessage")}</small></div>
          <button
            className="button button--primary"
            type="button"
            disabled={activeRun !== null}
            onClick={() => onRun(OperationActionValue.PREPARE_REVIEW, {
              target: reviewPreparation?.target ?? null,
              repositoryIds: reviewableIds,
            })}
          >{t("review.prepare")}</button>
        </div>
      ) : null}
      <div className="run-outcome-grid" aria-label={t("operations.latestOutcomes")}>
        {PRIMARY_ACTIONS.map((action) => {
          const detail = latestRuns.find((item) => item.run.action === action);
          return (
            <div className="run-outcome-item" key={action}>
              <span>{actionLabel(t, action)}</span>
              {detail ? (
                <>
                  <StatusBadge label={outcomeLabel(t, detail.outcome)} tone={outcomeTone(detail.outcome)} />
                  <small>
                    {t("operations.resultCount", {
                      completed: detail.run.progress.completed,
                      total: detail.run.progress.total,
                    })}
                  </small>
                </>
              ) : (
                <small>{t("operations.notRun")}</small>
              )}
            </div>
          );
        })}
      </div>
      {activeRun ? (
        <div className="active-run-control">
          <small>
            {t("operations.progress", {
              action: actionLabel(t, activeRun.action),
              completed: activeRun.progress.completed,
              total: activeRun.progress.total,
            })}
          </small>
          <button
            className="button button--secondary"
            type="button"
            disabled={activeRun.status === FleetRunStatusValue.CANCELLING}
            onClick={onCancel}
          >
            {activeRun.status === FleetRunStatusValue.CANCELLING ? t("operations.cancelling") : t("operations.cancel")}
          </button>
        </div>
      ) : stale > 0 ? (
        <small>{t("operations.staleHint", { stale, count: included })}</small>
      ) : ready === included && included > 0 ? (
        <small>{t("operations.scopeHint", { count: included })}</small>
      ) : (
        <small>{t("operations.initFirst", { ready, count: included })}</small>
      )}
    </section>
  );
}
