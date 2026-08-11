import { useCallback } from "react";

import { useApiClient, useReportMutationResult, useSetMutationIdentity } from "@/app/ApiClientProvider";
import type { DirectOperationAttempt } from "@/domain/api/models";
import type { WriteCommandResult } from "@/domain/mutations/WriteCommandResult";

export interface RecoveryActionsState {
  reconcile(operationId: string): Promise<WriteCommandResult<DirectOperationAttempt>>;
  acknowledge(operationId: string, note: string): Promise<WriteCommandResult<DirectOperationAttempt>>;
}

export function useRecoveryActions(): RecoveryActionsState {
  const client = useApiClient();
  const report = useReportMutationResult("recovery");
  const setIdentity = useSetMutationIdentity("recovery");
  const reconcile = useCallback(async (operationId: string) => {
    setIdentity(operationId);
    const result = await client.reconcileDirectAttempt(operationId);
    report(result);
    return result;
  }, [client, report, setIdentity]);
  const acknowledge = useCallback(async (operationId: string, note: string) => {
    setIdentity(operationId);
    const result = await client.acknowledgeDirectAttempt(operationId, note);
    report(result);
    return result;
  }, [client, report, setIdentity]);
  return { reconcile, acknowledge };
}
