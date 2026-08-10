import { useCallback } from "react";
import { useTranslation } from "react-i18next";

import { useApiClient } from "@/app/ApiClientProvider";
import { useReadResource } from "@/app/reads/useReadResource";
import type { PrivacyStatus } from "@/domain/api/models";
import type { ReadResource } from "@/domain/reads/ReadResource";

export interface PrivacyStatusState { resource: ReadResource<PrivacyStatus> }

export function usePrivacyStatus(refreshToken = 0): PrivacyStatusState {
  const client = useApiClient();
  const { t } = useTranslation();
  const request = useCallback((signal: AbortSignal) => client.privacy({ signal }), [client]);
  const { resource } = useReadResource({
    scope: "privacy",
    source: "GET /privacy",
    refreshToken,
    errorMessage: t("errors.refresh"),
    request,
  });
  return { resource };
}
