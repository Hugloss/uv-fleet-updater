import { useTranslation } from "react-i18next";

import { OperationAction as OperationActionValue } from "@/domain/api/generated/enums";
import type { FleetRunDetail, FleetSummary, OperationAction, OperationReport, OperationTarget } from "@/domain/api/models";
import { StatusBadge } from "@/components/common/StatusBadge";
import { OperationResultCard } from "@/features/history/components/OperationResultCard";
import {
  actionKey,
  outcomeKey,
  outcomeTone,
  requiresReadyInit,
  runStatusKey,
  runStatusTone,
  targetLabel,
} from "@/domain/presentation/operations";

interface RunDetailProps {
  detail: FleetRunDetail;
  summary: FleetSummary | null;
  actionsDisabled: boolean;
  onRunAgain: (action: OperationAction, options?: { target?: OperationTarget | null; repositoryIds?: string[] }) => void;
}

function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(new Date(value));
}

function operationByRepository(detail: FleetRunDetail): Map<string, OperationReport> {
  return new Map((detail.operations ?? []).map((report) => [report.repository.repository_id, report]));
}

export function RunDetail({ detail, summary, actionsDisabled, onRunAgain }: RunDetailProps) {
  const { t } = useTranslation();
  const { run } = detail;
  const operations = operationByRepository(detail);
  const included = summary?.included ?? 0;
  const ready = summary?.ready_for_update ?? 0;
  const rerunBlocked =
    run.action === OperationActionValue.PREPARE_REVIEW ||
    run.action === OperationActionValue.ADOPT_UV ||
    actionsDisabled ||
    included === 0 ||
    (requiresReadyInit(run.action) && ready !== included);

  return (
    <div className="run-detail">
      <div className="run-detail-heading">
        <div>
          <span className="eyebrow">{t("history.runDetail")}</span>
          <h3>{t(actionKey(run.action))}</h3>
          <small>{run.fleet_run_id}</small>
        </div>
        <div className="run-detail-badges">
          <StatusBadge label={t(outcomeKey(detail.outcome))} tone={outcomeTone(detail.outcome)} />
          <StatusBadge label={t(runStatusKey(run.status))} tone={runStatusTone(run.status)} />
        </div>
      </div>

      <dl className="run-meta-grid">
        <div><dt>{t("history.accepted")}</dt><dd>{formatDate(run.accepted_at)}</dd></div>
        <div><dt>{t("history.started")}</dt><dd>{formatDate(run.started_at)}</dd></div>
        <div><dt>{t("history.finished")}</dt><dd>{formatDate(run.finished_at)}</dd></div>
        <div><dt>{t("history.progressLabel")}</dt><dd>{run.progress.completed} / {run.progress.total}</dd></div>
        {run.target ? <div><dt>{t("history.target")}</dt><dd>{targetLabel(run.target)}</dd></div> : null}
      </dl>

      {run.failure ? (
        <div className="history-alert">
          <strong>{t("history.runError")}</strong>
          <span>{run.failure.message}</span>
          <small>{run.failure.code} · {run.failure.stage}</small>
          {(run.failure.attempts ?? []).length > 0 ? (
            <>
              <strong>{t("history.recoveryAttempts")}</strong>
              <ul>
                {(run.failure.attempts ?? []).map((attempt) => (
                  <li key={attempt.operation_id}>
                    <code>{attempt.repository_id}</code> · <code>{attempt.operation_id}</code>
                  </li>
                ))}
              </ul>
              <small>{t("history.inspectBeforeRetry")}</small>
            </>
          ) : null}
        </div>
      ) : null}

      {run.action !== OperationActionValue.PREPARE_REVIEW && run.action !== OperationActionValue.ADOPT_UV ? (
        <div className="run-detail-actions">
          <button
            className="button button--secondary"
            type="button"
            disabled={rerunBlocked}
            onClick={() => onRunAgain(run.action, {
              target: run.target ?? null,
              repositoryIds: run.targets.map((target) => target.repository_id),
            })}
          >
            {t("history.runAgain", { action: t(actionKey(run.action)) })}
          </button>
          {rerunBlocked && requiresReadyInit(run.action) && included > 0 ? (
            <small>{t("history.reinitializeBeforeRerun")}</small>
          ) : null}
        </div>
      ) : null}

      <div className="run-target-results">
        {run.targets.map((target) => {
          const report = operations.get(target.repository_id);
          return report ? (
            <OperationResultCard key={target.repository_id} report={report} />
          ) : (
            <article className="operation-result-card operation-result-card--incomplete" key={target.repository_id}>
              <div className="operation-result-heading">
                <div><strong>{target.name}</strong><small>{target.path}</small></div>
                <StatusBadge label={t("history.notCompleted")} tone="neutral" />
              </div>
            </article>
          );
        })}
      </div>
    </div>
  );
}
