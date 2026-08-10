import { useCallback } from "react";
import { useApiClient, useReportMutationResult, useSetMutationIdentity } from "@/app/ApiClientProvider";
import type { WriteCommandResult } from "@/domain/mutations/WriteCommandResult";

export interface DeleteWorkflowState {
  remove(id: string): Promise<WriteCommandResult<void>>;
}

export function useDeleteWorkflow(): DeleteWorkflowState {
  const client = useApiClient();
  const reportMutationResult = useReportMutationResult("workflows");
  const setMutationIdentity = useSetMutationIdentity("workflows");
  const remove = useCallback(async (id: string) => {
    setMutationIdentity(id);
    const result = await client.deleteWorkflow(id);
    reportMutationResult(result);
    return result;
  }, [client, reportMutationResult, setMutationIdentity]);
  return { remove };
}
