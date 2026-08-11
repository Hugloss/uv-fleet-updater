import { useCallback } from "react";
import { useTranslation } from "react-i18next";

import { useApiClient } from "@/app/ApiClientProvider";
import { useReadResource } from "@/app/reads/useReadResource";
import type { RecoveryStatus } from "@/domain/api/models";
import type { ReadResource } from "@/domain/reads/ReadResource";

export interface RecoveryStatusState {
  readonly resource: ReadResource<RecoveryStatus>;
  refresh(): Promise<RecoveryStatus | null>;
}

export function useRecoveryStatus(refreshToken = 0): RecoveryStatusState {
  const client = useApiClient();
  const { t } = useTranslation();
  const request = useCallback((signal: AbortSignal) => client.recoveryStatus({ signal }), [client]);
  const { resource, refresh } = useReadResource({
    scope: "recovery",
    source: "GET /recovery",
    refreshToken,
    errorMessage: t("errors.recovery"),
    request,
  });
  return { resource, refresh };
}
