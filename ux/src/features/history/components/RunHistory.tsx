import { useTranslation } from "react-i18next";

import type {
  FleetRunDetail,
  FleetRunHistoryItem,
  OperationTarget,
  FleetSummary,
  OperationAction,
} from "@/api/models";
import { EmptyState } from "@/components/EmptyState";
import { StatusBadge } from "@/components/StatusBadge";
import { RunDetail } from "@/features/history/components/RunDetail";
import { actionLabel, outcomeLabel, outcomeTone } from "@/features/operations/presentation";

interface RunHistoryProps {
  items: FleetRunHistoryItem[];
  selected: FleetRunDetail | null;
  loading: boolean;
  detailLoading: boolean;
  hasMore: boolean;
  summary: FleetSummary | null;
  actionsDisabled: boolean;
  onSelect: (runId: string) => void;
  onLoadMore: () => void;
  onRunAgain: (action: OperationAction, options?: { target?: OperationTarget | null; repositoryIds?: string[] }) => void;
}

function formatDate(value: string): string {
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(new Date(value));
}

export function RunHistory({
  items,
  selected,
  loading,
  detailLoading,
  hasMore,
  summary,
  actionsDisabled,
  onSelect,
  onLoadMore,
  onRunAgain,
}: RunHistoryProps) {
  const { t } = useTranslation();

  return (
    <section className="panel history-panel" aria-label={t("history.title")}>
      <div className="section-heading">
        <div>
          <span className="eyebrow">{t("history.eyebrow")}</span>
          <h2>{t("history.title")}</h2>
          <p>{t("history.description")}</p>
        </div>
      </div>

      {loading && items.length === 0 ? <p>{t("history.loading")}</p> : null}
      {!loading && items.length === 0 ? (
        <EmptyState title={t("history.emptyTitle")} message={t("history.emptyMessage")} />
      ) : null}

      {items.length > 0 ? (
        <div className="history-layout">
          <div className="history-list" role="list">
            {items.map((item) => (
              <button
                className={`history-row${selected?.run.fleet_run_id === item.run.fleet_run_id ? " history-row--selected" : ""}`}
                key={item.run.fleet_run_id}
                type="button"
                onClick={() => onSelect(item.run.fleet_run_id)}
              >
                <span className="history-row-main">
                  <strong>{actionLabel(t, item.run.action)}</strong>
                  <small>{formatDate(item.run.accepted_at)}</small>
                </span>
                <span className="history-row-result">
                  <StatusBadge label={outcomeLabel(t, item.outcome)} tone={outcomeTone(item.outcome)} />
                  <small>{item.run.progress.completed} / {item.run.progress.total}</small>
                </span>
              </button>
            ))}
            {hasMore ? (
              <button className="button button--secondary history-load-more" type="button" disabled={loading} onClick={onLoadMore}>
                {loading ? t("history.loading") : t("history.loadMore")}
              </button>
            ) : null}
          </div>

          <div className="history-detail-shell">
            {detailLoading ? <p>{t("history.loadingDetail")}</p> : null}
            {!detailLoading && selected ? (
              <RunDetail
                detail={selected}
                summary={summary}
                actionsDisabled={actionsDisabled}
                onRunAgain={onRunAgain}
              />
            ) : null}
            {!detailLoading && !selected ? <p className="history-select-hint">{t("history.selectRun")}</p> : null}
          </div>
        </div>
      ) : null}
    </section>
  );
}
