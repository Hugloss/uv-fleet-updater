import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { useApiClient } from "@/app/ApiClientProvider";
import { useReadResource } from "@/app/reads/useReadResource";
import type { FleetRunHistoryItem, FleetRunHistoryPage } from "@/domain/api/models";
import type { ReadFailure, ReadResourceStatus } from "@/domain/reads/ReadResource";
import { historyPageRevision } from "@/domain/reads/readRevision";

export interface RunHistoryListState {
  readonly items: FleetRunHistoryItem[];
  readonly status: ReadResourceStatus;
  readonly failure: ReadFailure | null;
  readonly hasMore: boolean;
  refresh(): Promise<FleetRunHistoryPage | null>;
  loadMore(): Promise<void>;
}

export function useRunHistoryList(refreshToken = 0): RunHistoryListState {
  const client = useApiClient();
  const { t } = useTranslation();
  const [items, setItems] = useState<FleetRunHistoryItem[]>([]);
  const [cursor, setCursor] = useState<number | null>(null);
  const firstRequest = useCallback((signal: AbortSignal) => client.fleetRunHistory(undefined, 12, { signal }), [client]);
  const first = useReadResource({
    scope: "history-list",
    source: "GET /fleet/runs",
    refreshToken,
    errorMessage: t("errors.history"),
    request: firstRequest,
    revision: historyPageRevision,
  });
  const moreRequest = useCallback(
    (signal: AbortSignal) => client.fleetRunHistory(cursor ?? undefined, 12, { signal }),
    [client, cursor],
  );
  const more = useReadResource({
    scope: "history-list-more",
    source: "GET /fleet/runs?before_revision",
    identity: cursor === null ? null : String(cursor),
    enabled: cursor !== null,
    auto: false,
    errorMessage: t("errors.history"),
    request: moreRequest,
    revision: historyPageRevision,
  });

  useEffect(() => {
    if (first.resource.data === null) return;
    setItems(first.resource.data.items);
    setCursor(first.resource.data.next_before_revision ?? null);
  }, [first.resource.revision, first.resource.data]);

  const loadMore = useCallback(async () => {
    if (cursor === null) return;
    const page = await more.refresh();
    if (page === null) return;
    setItems((current) => mergeHistory(current, page.items));
    setCursor(page.next_before_revision ?? null);
  }, [cursor, more]);

  const failure = first.resource.failure ?? more.resource.failure;
  const status = more.resource.status === "read-loading" || more.resource.status === "read-refreshing"
    ? more.resource.status
    : first.resource.status;
  return { items, status, failure, hasMore: cursor !== null, refresh: first.refresh, loadMore };
}

function mergeHistory(current: FleetRunHistoryItem[], additional: FleetRunHistoryItem[]): FleetRunHistoryItem[] {
  const seen = new Set(current.map((item) => item.run.fleet_run_id));
  return [...current, ...additional.filter((item) => !seen.has(item.run.fleet_run_id))];
}
