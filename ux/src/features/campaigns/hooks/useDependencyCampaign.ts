import { useCallback, useState } from "react";
import { useTranslation } from "react-i18next";

import { useApiClient } from "@/app/ApiClientProvider";
import { useReadResource } from "@/app/reads/useReadResource";
import type { DependencyCampaignPreview } from "@/domain/api/models";
import type { ReadResource } from "@/domain/reads/ReadResource";

export interface DependencyCampaignState {
  resource: ReadResource<DependencyCampaignPreview>;
  load(packageName: string): void;
}

export function useDependencyCampaign(refreshToken = 0): DependencyCampaignState {
  const client = useApiClient();
  const { t } = useTranslation();
  const [packageName, setPackageName] = useState<string | null>(null);
  const request = useCallback(
    (signal: AbortSignal) => client.dependencyCampaign(packageName ?? "", { signal }),
    [client, packageName],
  );
  const { resource } = useReadResource({
    scope: "dependency-campaign",
    source: "GET /fleet/campaigns/dependency/:package",
    identity: packageName,
    enabled: packageName !== null,
    refreshToken,
    errorMessage: t("errors.campaign"),
    request,
  });
  return { resource, load: setPackageName };
}
