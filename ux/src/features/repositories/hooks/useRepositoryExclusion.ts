import { useCallback } from "react";

import { useApiClient, useReportMutationResult, useSetMutationIdentity } from "@/app/ApiClientProvider";
import type { RepositoryCatalogEntry } from "@/domain/api/models";
import type { WriteCommandResult } from "@/domain/mutations/WriteCommandResult";

export interface RepositoryExclusionState {
  setExcluded(repository: string, excluded: boolean): Promise<WriteCommandResult<RepositoryCatalogEntry>>;
}

export function useRepositoryExclusion(): RepositoryExclusionState {
  const client = useApiClient();
  const reportMutationResult = useReportMutationResult("repositories");
  const setMutationIdentity = useSetMutationIdentity("repositories");
  const setExcluded = useCallback(async (repository: string, excluded: boolean) => {
    setMutationIdentity(repository);
    const result = excluded ? await client.excludeRepository(repository) : await client.includeRepository(repository);
    reportMutationResult(result);
    return result;
  }, [client, reportMutationResult, setMutationIdentity]);
  return { setExcluded };
}
