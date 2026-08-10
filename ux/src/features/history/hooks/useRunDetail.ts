import { useCallback, useState } from "react";
import { useTranslation } from "react-i18next";

import { useApiClient } from "@/app/ApiClientProvider";
import { useReadResource } from "@/app/reads/useReadResource";
import type { FleetRunDetail } from "@/domain/api/models";
import type { ReadResource } from "@/domain/reads/ReadResource";

export interface RunDetailState {
  resource: ReadResource<FleetRunDetail>;
  select(runId: string): void;
  clear(): void;
}

export function useRunDetail(): RunDetailState {
  const client = useApiClient();
  const { t } = useTranslation();
  const [runId, setRunId] = useState<string | null>(null);
  const request = useCallback(
    (signal: AbortSignal) => client.fleetRunDetail(runId ?? "", { signal }),
    [client, runId],
  );
  const { resource, clear: clearResource } = useReadResource({
    scope: "history-detail",
    source: "GET /fleet/runs/:runId",
    identity: runId,
    enabled: runId !== null,
    errorMessage: t("errors.runDetail"),
    request,
  });
  const clear = useCallback(() => {
    setRunId(null);
    clearResource();
  }, [clearResource]);
  return { resource, select: setRunId, clear };
}
