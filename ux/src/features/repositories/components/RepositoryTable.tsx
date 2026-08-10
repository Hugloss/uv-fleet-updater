import type { TFunction } from "i18next";
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";

import { FleetScope, GitBranchState, OperationAction as OperationActionValue, ReadinessState as ReadinessValue, ResultFreshness, Verdict as VerdictValue } from "@/api/generated/enums";
import type { FleetRepository, OperationAction, ReadinessState, Verdict } from "@/api/models";
import { StatusBadge } from "@/components/StatusBadge";
import { verdictLabel, verdictTone } from "@/features/operations/presentation";
import { explanationCopy } from "@/features/repositories/explanations";

interface RepositoryTableProps {
  repositories: FleetRepository[];
  selectedIds?: string[];
  onSelectionChange?: (ids: string[]) => void;
  onSetExcluded: (repository: string, excluded: boolean) => void;
  actionsDisabled?: boolean;
  advanced?: boolean;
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

function operationVerdict(repository: FleetRepository, action: OperationAction): Verdict {
  if (repository.scope === FleetScope.EXCLUDED) return VerdictValue.NOT_CHECKED;
  switch (action) {
    case OperationActionValue.PLAN: return repository.plan?.report.repository_verdict ?? VerdictValue.NOT_CHECKED;
    case OperationActionValue.UPDATE: return repository.update?.report.repository_verdict ?? VerdictValue.NOT_CHECKED;
    case OperationActionValue.VERIFY: return repository.verify?.report.repository_verdict ?? VerdictValue.NOT_CHECKED;
    default: return VerdictValue.NOT_CHECKED;
  }
}

export function RepositoryTable({ repositories, selectedIds = [], onSelectionChange, onSetExcluded, actionsDisabled = false, advanced = false }: RepositoryTableProps) {
  const { t } = useTranslation();
  const [filter, setFilter] = useState<"all" | "attention" | "ready">("all");
  const [query, setQuery] = useState("");
  const selected = useMemo(() => new Set(selectedIds), [selectedIds]);
  const included = repositories.filter((repo) => repo.scope === FleetScope.INCLUDED);
  const visible = repositories.filter((repo) => {
    if (query && !`${repo.repository.name} ${repo.repository.path}`.toLowerCase().includes(query.toLowerCase())) return false;
    if (filter === "attention") return repo.readiness_state === ReadinessValue.FAILED || repo.readiness_state === ReadinessValue.MANUAL_ACTION_REQUIRED;
    if (filter === "ready") return repo.readiness_state === ReadinessValue.READY;
    return true;
  });

  const selectAll = () => onSelectionChange?.(included.map((repo) => repo.repository.repository_id));
  const selectAttention = () => onSelectionChange?.(included.filter((repo) => repo.readiness_state === ReadinessValue.FAILED || repo.readiness_state === ReadinessValue.MANUAL_ACTION_REQUIRED).map((repo) => repo.repository.repository_id));
  const selectReady = () => onSelectionChange?.(included.filter((repo) => repo.readiness_state === ReadinessValue.READY).map((repo) => repo.repository.repository_id));

  return <>
    {onSelectionChange ? <div className="repository-toolbar">
      <div className="repository-selection"><strong>{t("repositories.selection.selected", { count: selected.size })}</strong><button className="text-button" type="button" onClick={selectAll}>{t("repositories.selection.all")}</button><button className="text-button" type="button" onClick={selectReady}>{t("repositories.selection.ready")}</button><button className="text-button" type="button" onClick={selectAttention}>{t("repositories.selection.attention")}</button><button className="text-button" type="button" onClick={() => onSelectionChange([])}>{t("repositories.selection.clear")}</button></div>
      <div className="repository-filters"><input aria-label={t("repositories.search")} placeholder={t("repositories.search")} value={query} onChange={(event) => setQuery(event.target.value)} />{(["all", "attention", "ready"] as const).map((item) => <button className={filter === item ? "filter-chip filter-chip--active" : "filter-chip"} key={item} type="button" onClick={() => setFilter(item)}>{t(`repositories.filters.${item}`)}</button>)}</div>
    </div> : null}
    <div className="table-shell">
      <table>
        <thead><tr>
          {onSelectionChange ? <th className="selection-column"><span className="sr-only">{t("repositories.selection.column")}</span></th> : null}
          <th>{t("repositories.columns.repository")}</th>
          <th>{t("repositories.columns.readiness")}</th>
          <th>{t("repositories.columns.reason")}</th>
          <th>{t("repositories.columns.nextAction")}</th>
          {advanced ? <><th>{t("repositories.columns.scope")}</th><th>{t("repositories.columns.branch")}</th><th>{t("repositories.columns.lastPlan")}</th><th>{t("repositories.columns.lastUpdate")}</th><th>{t("repositories.columns.lastVerify")}</th></> : null}
          <th>{t("repositories.columns.action")}</th>
        </tr></thead>
        <tbody>{visible.map((repo) => {
          const copy = explanationCopy(t, repo.guidance.reason_code);
          const id = repo.repository.repository_id;
          return <tr className={repo.scope === FleetScope.EXCLUDED ? "repository-row--excluded" : undefined} key={id}>
            {onSelectionChange ? <td className="selection-column"><input aria-label={t("repositories.selection.repository", { name: repo.repository.name })} type="checkbox" disabled={repo.scope === FleetScope.EXCLUDED} checked={selected.has(id)} onChange={(event) => onSelectionChange(event.target.checked ? [...selected, id] : [...selected].filter((item) => item !== id))} /></td> : null}
            <td><strong>{repo.repository.name}</strong><small>{repo.repository.path}</small></td>
            <td><StatusBadge label={readinessLabel(t, repo.readiness_state)} tone={readinessTone(repo.readiness_state)} /></td>
            <td>{copy.what}</td><td>{copy.nextAction}</td>
            {advanced ? <><td><StatusBadge label={t(repo.scope === FleetScope.EXCLUDED ? "repositories.scope.excluded" : "repositories.scope.included")} tone={repo.scope === FleetScope.EXCLUDED ? "neutral" : "success"} /></td><td>{branchLabel(t, repo, t("repositories.notChecked"))}</td><td><StatusBadge label={verdictLabel(t, operationVerdict(repo, OperationActionValue.PLAN))} tone={verdictTone(operationVerdict(repo, OperationActionValue.PLAN))} /></td><td><StatusBadge label={verdictLabel(t, operationVerdict(repo, OperationActionValue.UPDATE))} tone={verdictTone(operationVerdict(repo, OperationActionValue.UPDATE))} /></td><td><StatusBadge label={verdictLabel(t, operationVerdict(repo, OperationActionValue.VERIFY))} tone={verdictTone(operationVerdict(repo, OperationActionValue.VERIFY))} /></td></> : null}
            <td><button className="text-button" type="button" disabled={actionsDisabled} onClick={() => onSetExcluded(repo.repository.path, repo.scope !== FleetScope.EXCLUDED)}>{t(repo.scope === FleetScope.EXCLUDED ? "repositories.actions.include" : "repositories.actions.exclude")}</button></td>
          </tr>;
        })}</tbody>
      </table>
    </div>
  </>;
}
