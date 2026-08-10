import { useCallback } from "react";
import { useTranslation } from "react-i18next";

import { useApiClient } from "@/app/ApiClientProvider";
import { useReadResource } from "@/app/reads/useReadResource";
import type { AdoptUvPreview } from "@/domain/api/models";
import type { ReadResource } from "@/domain/reads/ReadResource";

export interface AdoptUvPreviewState { resource: ReadResource<AdoptUvPreview> }

export function useAdoptUvPreview(enabled: boolean, refreshToken = 0): AdoptUvPreviewState {
  const client = useApiClient();
  const { t } = useTranslation();
  const request = useCallback((signal: AbortSignal) => client.adoptUvPreview({ signal }), [client]);
  const { resource } = useReadResource({
    scope: "migration-preview",
    source: "GET /fleet/adopt-uv",
    enabled,
    refreshToken,
    errorMessage: t("errors.refresh"),
    request,
  });
  return { resource };
}
