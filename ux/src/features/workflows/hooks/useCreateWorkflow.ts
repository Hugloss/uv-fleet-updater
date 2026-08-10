import { useCallback } from "react";
import { useApiClient, useReportMutationResult, useSetMutationIdentity } from "@/app/ApiClientProvider";
import type { WorkflowCreate, WorkflowDefinition } from "@/domain/api/models";
import type { WriteCommandResult } from "@/domain/mutations/WriteCommandResult";

export interface CreateWorkflowState {
  create(workflow: WorkflowCreate): Promise<WriteCommandResult<WorkflowDefinition>>;
}

export function useCreateWorkflow(): CreateWorkflowState {
  const client = useApiClient();
  const reportMutationResult = useReportMutationResult("workflows");
  const setMutationIdentity = useSetMutationIdentity("workflows");
  const create = useCallback(async (workflow: WorkflowCreate) => {
    setMutationIdentity("new-workflow");
    const result = await client.createWorkflow(workflow);
    reportMutationResult(result);
    return result;
  }, [client, reportMutationResult, setMutationIdentity]);
  return { create };
}
