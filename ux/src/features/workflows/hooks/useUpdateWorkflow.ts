import { useCallback } from "react";
import { useApiClient, useReportMutationResult, useSetMutationIdentity } from "@/app/ApiClientProvider";
import type { WorkflowCreate, WorkflowDefinition } from "@/domain/api/models";
import type { WriteCommandResult } from "@/domain/mutations/WriteCommandResult";

export interface UpdateWorkflowState {
  update(id: string, workflow: WorkflowCreate): Promise<WriteCommandResult<WorkflowDefinition>>;
}

export function useUpdateWorkflow(): UpdateWorkflowState {
  const client = useApiClient();
  const reportMutationResult = useReportMutationResult("workflows");
  const setMutationIdentity = useSetMutationIdentity("workflows");
  const update = useCallback(async (id: string, workflow: WorkflowCreate) => {
    setMutationIdentity(id);
    const result = await client.updateWorkflow(id, workflow);
    reportMutationResult(result);
    return result;
  }, [client, reportMutationResult, setMutationIdentity]);
  return { update };
}
