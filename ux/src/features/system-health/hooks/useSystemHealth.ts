import { useCallback } from "react";
import { useTranslation } from "react-i18next";

import { useApiClient } from "@/app/ApiClientProvider";
import { useReadResource } from "@/app/reads/useReadResource";
import type { SystemHealth } from "@/domain/api/models";
import type { ReadResource } from "@/domain/reads/ReadResource";

export interface SystemHealthState { resource: ReadResource<SystemHealth> }

export function useSystemHealth(refreshToken = 0): SystemHealthState {
  const client = useApiClient();
  const { t } = useTranslation();
  const request = useCallback((signal: AbortSignal) => client.health({ signal }), [client]);
  const { resource } = useReadResource({
    scope: "health",
    source: "GET /health",
    refreshToken,
    errorMessage: t("errors.refresh"),
    request,
  });
  return { resource };
}
