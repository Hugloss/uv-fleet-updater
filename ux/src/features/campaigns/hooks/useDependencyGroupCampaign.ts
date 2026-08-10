import { useCallback, useState } from "react";
import { useTranslation } from "react-i18next";

import { useApiClient } from "@/app/ApiClientProvider";
import { useReadResource } from "@/app/reads/useReadResource";
import type { DependencyGroupCampaignPreview } from "@/domain/api/models";
import type { ReadResource } from "@/domain/reads/ReadResource";

export interface DependencyGroupCampaignState {
  resource: ReadResource<DependencyGroupCampaignPreview>;
  load(group: string): void;
}

export function useDependencyGroupCampaign(refreshToken = 0): DependencyGroupCampaignState {
  const client = useApiClient();
  const { t } = useTranslation();
  const [group, setGroup] = useState<string | null>(null);
  const request = useCallback(
    (signal: AbortSignal) => client.dependencyGroupCampaign(group ?? "", { signal }),
    [client, group],
  );
  const { resource } = useReadResource({
    scope: "dependency-group-campaign",
    source: "GET /fleet/campaigns/group/:group",
    identity: group,
    enabled: group !== null,
    refreshToken,
    errorMessage: t("errors.groupCampaign"),
    request,
  });
  return { resource, load: setGroup };
}
