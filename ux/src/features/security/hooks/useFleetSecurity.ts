import { useCallback } from "react";
import { useTranslation } from "react-i18next";

import { useApiClient } from "@/app/ApiClientProvider";
import { useReadResource } from "@/app/reads/useReadResource";
import type { FleetSecuritySummary } from "@/domain/api/models";
import type { ReadResource } from "@/domain/reads/ReadResource";

export interface FleetSecurityState { resource: ReadResource<FleetSecuritySummary> }

export function useFleetSecurity(enabled: boolean, refreshToken = 0): FleetSecurityState {
  const client = useApiClient();
  const { t } = useTranslation();
  const request = useCallback((signal: AbortSignal) => client.fleetSecurity({ signal }), [client]);
  const { resource } = useReadResource({
    scope: "fleet-security",
    source: "GET /fleet/security",
    enabled,
    refreshToken,
    errorMessage: t("errors.refresh"),
    request,
  });
  return { resource };
}
