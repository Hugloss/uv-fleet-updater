import { useCallback, useState } from "react";
import { useTranslation } from "react-i18next";

import { useApiClient } from "@/app/ApiClientProvider";
import { useReadResource } from "@/app/reads/useReadResource";
import type { PythonCampaignPreview } from "@/domain/api/models";
import type { ReadResource } from "@/domain/reads/ReadResource";

interface PythonPreviewRequest { readonly version: string; readonly minimumSupported: boolean }

export interface PythonCampaignState {
  resource: ReadResource<PythonCampaignPreview>;
  load(version: string, minimumSupported: boolean): void;
}

export function usePythonCampaign(refreshToken = 0): PythonCampaignState {
  const client = useApiClient();
  const { t } = useTranslation();
  const [selection, setSelection] = useState<PythonPreviewRequest | null>(null);
  const identity = selection === null ? null : `${selection.version}:${selection.minimumSupported}`;
  const request = useCallback(
    (signal: AbortSignal) => client.pythonCampaign(selection?.version ?? "", selection?.minimumSupported ?? false, { signal }),
    [client, selection],
  );
  const { resource } = useReadResource({
    scope: "python-campaign",
    source: "GET /fleet/campaigns/python/:version",
    identity,
    enabled: selection !== null,
    refreshToken,
    errorMessage: t("errors.pythonCampaign"),
    request,
  });
  const load = useCallback((version: string, minimumSupported: boolean) => setSelection({ version, minimumSupported }), []);
  return { resource, load };
}
