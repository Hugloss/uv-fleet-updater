import { useTranslation } from "react-i18next";

import { useMutationBusy } from "@/app/ApiClientProvider";
import { useFleetRunActions, useFleetRunRevision, useFleetRunStatus } from "@/app/FleetRunProvider";
import { ErrorBanner } from "@/components/common/ErrorBanner";
import { PageHeading } from "@/components/common/PageHeading";
import { useFleetSnapshot } from "@/features/fleet/FleetFeature";
import { RunHistory, useRunDetail, useRunHistoryList } from "@/features/history/HistoryFeature";

export function HistoryPage({ refreshToken }: { refreshToken: number }) {
  const { t } = useTranslation();
  const runRevision = useFleetRunRevision();
  const runStatus = useFleetRunStatus();
  const runActions = useFleetRunActions();
  const mutationBusy = useMutationBusy();
  const history = useRunHistoryList(refreshToken + runRevision);
  const detail = useRunDetail();
  const fleet = useFleetSnapshot(refreshToken + runRevision);
  const error = history.status === "read-error"
    ? history.failure?.message ?? null
    : detail.resource.status === "read-error"
      ? detail.resource.failure?.message ?? null
      : fleet.resource.status === "read-error"
        ? fleet.resource.failure?.message ?? null
        : runStatus.error;

  return <main className="page">
    <PageHeading eyebrow={t("history.eyebrow")} title={t("history.pageTitle")} description={t("history.pageDescription")} />
    {error ? <ErrorBanner message={error} /> : null}
    <RunHistory
      items={history.items}
      selected={detail.resource.data}
      loading={history.status === "read-loading" || history.status === "read-refreshing"}
      detailLoading={detail.resource.status === "read-loading" || detail.resource.status === "read-refreshing"}
      hasMore={history.hasMore}
      summary={fleet.resource.data?.summary ?? null}
      actionsDisabled={runStatus.activeRun !== null || mutationBusy}
      onSelect={detail.select}
      onLoadMore={() => void history.loadMore()}
      onClearSelection={detail.clear}
      onRunAgain={(action, options) => void runActions.runFleet(action, options)}
    />
  </main>;
}
