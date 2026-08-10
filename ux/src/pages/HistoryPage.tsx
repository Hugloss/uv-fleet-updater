import { useEffect } from "react";
import { useTranslation } from "react-i18next";

import { ErrorBanner } from "@/components/ErrorBanner";
import { RunHistory } from "@/features/history/components/RunHistory";
import type { OverviewData } from "@/features/overview/hooks/useOverviewData";

export function HistoryPage({ state }: { state: OverviewData }) {
  const { t } = useTranslation();
  useEffect(() => { void state.refreshHistory(); }, [state.refreshHistory]);
  return <main className="page"><header className="page-heading"><div><span className="eyebrow">{t("history.eyebrow")}</span><h1>{t("history.pageTitle")}</h1><p>{t("history.pageDescription")}</p></div></header>{state.error ? <ErrorBanner message={state.error} /> : null}<RunHistory items={state.runHistory} selected={state.selectedRun} loading={state.historyLoading} detailLoading={state.detailLoading} hasMore={state.hasMoreHistory} summary={state.fleet?.summary ?? null} actionsDisabled={state.activeRun !== null} onSelect={(runId) => void state.selectRun(runId)} onLoadMore={() => void state.loadMoreHistory()} onRunAgain={(action, options) => void state.runFleet(action, options)} /></main>;
}
