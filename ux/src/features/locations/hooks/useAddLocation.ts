import { useCallback } from "react";

import { useApiClient, useReportMutationResult, useSetMutationIdentity } from "@/app/ApiClientProvider";
import type { LocationsResponse } from "@/domain/api/models";
import type { WriteCommandResult } from "@/domain/mutations/WriteCommandResult";

export interface AddLocationState {
  add(path: string): Promise<WriteCommandResult<LocationsResponse>>;
}

export function useAddLocation(): AddLocationState {
  const client = useApiClient();
  const reportMutationResult = useReportMutationResult("locations");
  const setMutationIdentity = useSetMutationIdentity("locations");
  const add = useCallback(async (path: string) => {
    setMutationIdentity(path);
    const result = await client.addLocation(path);
    reportMutationResult(result);
    return result;
  }, [client, reportMutationResult, setMutationIdentity]);
  return { add };
}
