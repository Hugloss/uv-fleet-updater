import { useCallback } from "react";
import { useTranslation } from "react-i18next";

import { useApiClient } from "@/app/ApiClientProvider";
import { useReadResource } from "@/app/reads/useReadResource";
import type { FleetSnapshot } from "@/domain/api/models";
import type { ReadResource } from "@/domain/reads/ReadResource";
import { fleetSnapshotRevision } from "@/domain/reads/readRevision";

export interface FleetSnapshotState {
  resource: ReadResource<FleetSnapshot>;
  refresh(): Promise<FleetSnapshot | null>;
}

export function useFleetSnapshot(refreshToken = 0): FleetSnapshotState {
  const client = useApiClient();
  const { t } = useTranslation();
  const request = useCallback((signal: AbortSignal) => client.fleet({ signal }), [client]);
  const { resource, refresh } = useReadResource({
    scope: "fleet",
    source: "GET /fleet",
    refreshToken,
    errorMessage: t("errors.refresh"),
    request,
    revision: fleetSnapshotRevision,
  });
  return { resource, refresh };
}
