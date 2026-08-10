import type { TFunction } from "i18next";
import { useTranslation } from "react-i18next";

import { FleetScope, GitBranchState, OperationAction as OperationActionValue, ReadinessState as ReadinessValue, ResultFreshness, Verdict as VerdictValue } from "@/api/generated/enums";
import type { FleetRepository, OperationAction, ReadinessState, Verdict } from "@/api/models";
import { StatusBadge } from "@/components/StatusBadge";
import { verdictLabel, verdictTone } from "@/features/operations/presentation";
import { explanationCopy } from "@/features/repositories/explanations";

interface RepositoryTableProps {
  repositories: FleetRepository[];
  onSetExcluded: (repository: string, excluded: boolean) => void;
  actionsDisabled?: boolean;
}

type BadgeTone = "success" | "info" | "warning" | "danger" | "neutral";

function readinessTone(readiness: ReadinessState): BadgeTone {
  if (readiness === ReadinessValue.READY) return "success";
  if (readiness === ReadinessValue.STALE || readiness === ReadinessValue.MANUAL_ACTION_REQUIRED) return "warning";
  if (readiness === ReadinessValue.FAILED) return "danger";
  return "neutral";
}

function readinessLabel(t: TFunction, readiness: ReadinessState): string {
  switch (readiness) {
    case ReadinessValue.NOT_CHECKED: return t("repositories.readiness.NOT_CHECKED");
    case ReadinessValue.READY: return t("repositories.readiness.READY");
    case ReadinessValue.STALE: return t("repositories.readiness.STALE");
    case ReadinessValue.MANUAL_ACTION_REQUIRED: return t("repositories.readiness.MANUAL_ACTION_REQUIRED");
    case ReadinessValue.FAILED: return t("repositories.readiness.FAILED");
  }
}

function branchLabel(t: TFunction, repository: FleetRepository, notChecked: string): string {
  if (repository.scope === FleetScope.EXCLUDED || repository.init?.freshness === ResultFreshness.STALE) return notChecked;
  const readiness = repository.init?.report.readiness;
  if (!readiness || readiness.branch_state === GitBranchState.NOT_CHECKED) return notChecked;
  if (readiness.branch_state === GitBranchState.DETACHED) return t("repositories.branch.DETACHED");
  if (readiness.branch_state === GitBranchState.UNAVAILABLE) return t("repositories.branch.UNAVAILABLE");
  return readiness.branch ?? t("repositories.branch.UNAVAILABLE");
}

function reasonLabel(t: TFunction, repository: FleetRepository): string {
  return explanationCopy(t, repository.guidance.reason_code).reason;
}

function nextActionLabel(t: TFunction, repository: FleetRepository): string {
  return explanationCopy(t, repository.guidance.reason_code).nextAction;
}

function operationVerdict(repository: FleetRepository, action: OperationAction): Verdict {
  if (repository.scope === FleetScope.EXCLUDED) return VerdictValue.NOT_CHECKED;
  switch (action) {
    case OperationActionValue.PLAN: return repository.plan?.report.repository_verdict ?? VerdictValue.NOT_CHECKED;
    case OperationActionValue.UPDATE: return repository.update?.report.repository_verdict ?? VerdictValue.NOT_CHECKED;
    case OperationActionValue.VERIFY: return repository.verify?.report.repository_verdict ?? VerdictValue.NOT_CHECKED;
    default: return VerdictValue.NOT_CHECKED;
  }
}

export function RepositoryTable({ repositories, onSetExcluded, actionsDisabled = false }: RepositoryTableProps) {
  const { t } = useTranslation();
  const notChecked = t("repositories.notChecked");

  return (
    <div className="table-shell">
      <table>
        <thead>
          <tr>
            <th>{t("repositories.columns.repository")}</th>
            <th>{t("repositories.columns.scope")}</th>
            <th>{t("repositories.columns.branch")}</th>
            <th>{t("repositories.columns.readiness")}</th>
            <th>{t("repositories.columns.lastPlan")}</th>
            <th>{t("repositories.columns.lastUpdate")}</th>
            <th>{t("repositories.columns.lastVerify")}</th>
            <th>{t("repositories.columns.reason")}</th>
            <th>{t("repositories.columns.nextAction")}</th>
            <th>{t("repositories.columns.action")}</th>
          </tr>
        </thead>
        <tbody>
          {repositories.map((repo) => {
            const lastPlan = operationVerdict(repo, OperationActionValue.PLAN);
            const lastUpdate = operationVerdict(repo, OperationActionValue.UPDATE);
            const lastVerify = operationVerdict(repo, OperationActionValue.VERIFY);
            return (
              <tr className={repo.scope === FleetScope.EXCLUDED ? "repository-row--excluded" : undefined} key={repo.repository.repository_id}>
                <td><strong>{repo.repository.name}</strong><small>{repo.repository.path}</small></td>
                <td>
                  <StatusBadge
                    label={t(repo.scope === FleetScope.EXCLUDED ? "repositories.scope.excluded" : "repositories.scope.included")}
                    tone={repo.scope === FleetScope.EXCLUDED ? "neutral" : "success"}
                  />
                </td>
                <td>{branchLabel(t, repo, notChecked)}</td>
                <td>
                  <StatusBadge
                    label={readinessLabel(t, repo.readiness_state)}
                    tone={readinessTone(repo.readiness_state)}
                  />
                </td>
                <td><StatusBadge label={verdictLabel(t, lastPlan)} tone={verdictTone(lastPlan)} /></td>
                <td><StatusBadge label={verdictLabel(t, lastUpdate)} tone={verdictTone(lastUpdate)} /></td>
                <td><StatusBadge label={verdictLabel(t, lastVerify)} tone={verdictTone(lastVerify)} /></td>
                <td>{reasonLabel(t, repo)}</td>
                <td>{nextActionLabel(t, repo)}</td>
                <td>
                  <button
                    className="text-button"
                    type="button"
                    disabled={actionsDisabled}
                    onClick={() => onSetExcluded(repo.repository.path, repo.scope !== FleetScope.EXCLUDED)}
                  >
                    {t(repo.scope === FleetScope.EXCLUDED ? "repositories.actions.include" : "repositories.actions.exclude")}
                  </button>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
