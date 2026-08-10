import { useCallback } from "react";
import { useTranslation } from "react-i18next";

import { useApiClient } from "@/app/ApiClientProvider";
import { useReadResource } from "@/app/reads/useReadResource";
import { WorkflowExecutionStatus } from "@/domain/api/generated/enums";
import type { WorkflowCatalog } from "@/domain/api/models";
import type { ReadResource } from "@/domain/reads/ReadResource";

const WORKFLOW_POLL_MS = 3000;

export interface WorkflowCatalogState {
  resource: ReadResource<WorkflowCatalog>;
  refresh(): Promise<WorkflowCatalog | null>;
}

export function useWorkflowCatalog(enabled: boolean, refreshToken = 0): WorkflowCatalogState {
  const client = useApiClient();
  const { t } = useTranslation();
  const request = useCallback((signal: AbortSignal) => client.workflows({ signal }), [client]);
  const { resource, refresh } = useReadResource({
    scope: "workflows",
    source: "GET /workflows",
    enabled,
    refreshToken,
    errorMessage: t("errors.workflow"),
    request,
    pollIntervalMs: WORKFLOW_POLL_MS,
    shouldPoll: hasRunningWorkflow,
  });

  return { resource, refresh };
}

function hasRunningWorkflow(catalog: WorkflowCatalog): boolean {
  return (catalog.workflows ?? []).some((item) =>
    item.latest_execution?.status === WorkflowExecutionStatus.RUNNING
    || item.latest_execution?.status === WorkflowExecutionStatus.QUEUED,
  );
}
