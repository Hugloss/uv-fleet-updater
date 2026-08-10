import { useCallback } from "react";
import { useApiClient, useReportMutationResult, useSetMutationIdentity } from "@/app/ApiClientProvider";
import type { WorkflowExecution } from "@/domain/api/models";
import type { WriteCommandResult } from "@/domain/mutations/WriteCommandResult";

export interface RunWorkflowState {
  run(id: string): Promise<WriteCommandResult<WorkflowExecution>>;
}

export function useRunWorkflow(): RunWorkflowState {
  const client = useApiClient();
  const reportMutationResult = useReportMutationResult("workflows");
  const setMutationIdentity = useSetMutationIdentity("workflows");
  const run = useCallback(async (id: string) => {
    setMutationIdentity(id);
    const result = await client.startWorkflow(id);
    reportMutationResult(result);
    return result;
  }, [client, reportMutationResult, setMutationIdentity]);
  return { run };
}
