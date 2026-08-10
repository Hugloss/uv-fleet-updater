import { useCallback } from "react";

import { useApiClient, useReportMutationResult, useSetMutationIdentity } from "@/app/ApiClientProvider";
import type { LocationsResponse } from "@/domain/api/models";
import type { WriteCommandResult } from "@/domain/mutations/WriteCommandResult";

export interface RemoveLocationState {
  remove(path: string): Promise<WriteCommandResult<LocationsResponse>>;
}

export function useRemoveLocation(): RemoveLocationState {
  const client = useApiClient();
  const reportMutationResult = useReportMutationResult("locations");
  const setMutationIdentity = useSetMutationIdentity("locations");
  const remove = useCallback(async (path: string) => {
    setMutationIdentity(path);
    const result = await client.removeLocation(path);
    reportMutationResult(result);
    return result;
  }, [client, reportMutationResult, setMutationIdentity]);
  return { remove };
}
