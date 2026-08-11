import { readRequest } from "@/app/api/httpTransport";
import { writeRequest, writeVoid, writeWithBody } from "@/app/api/mutationTransport";
import { decodeContract, decodeContractArray } from "@/domain/api/contracts";
import type { ApiClient, FleetRunOptions } from "@/domain/api/ApiClient";
import type { FleetRunState, OperationAction } from "@/domain/api/models";
import type { MutationController } from "@/domain/concurrency/MutationController";
import type { WriteCommandResult } from "@/domain/mutations/WriteCommandResult";

export function createApiClient(mutations: MutationController): ApiClient {
  return {
    health: (options) => readRequest("/health", (value) => decodeContract("SystemHealth", value), options),
    privacy: (options) => readRequest("/privacy", (value) => decodeContract("PrivacyResponse", value), options),
    fleet: (options) => readRequest("/fleet", (value) => decodeContract("FleetSnapshot", value), options),
    capabilities: (options) => readRequest("/capabilities", (value) => decodeContractArray("CapabilityInfo", value), options),
    fleetRunHistory: (beforeRevision, limit = 12, options) => {
      const params = new URLSearchParams({ limit: String(limit) });
      if (beforeRevision !== undefined) params.set("before_revision", String(beforeRevision));
      return readRequest(`/fleet/runs?${params.toString()}`, (value) => decodeContract("FleetRunHistoryPage", value), options);
    },
    fleetRunDetail: (runId, options) => readRequest(`/fleet/runs/${encodeURIComponent(runId)}`, (value) => decodeContract("FleetRunDetail", value), options),
    dependencyCampaign: (packageName, options) => readRequest(
      `/fleet/campaigns/dependency/${encodeURIComponent(packageName)}`,
      (value) => decodeContract("DependencyCampaignPreview", value),
      options,
    ),
    pythonCampaign: (version, minimumSupported = false, options) => readRequest(
      `/fleet/campaigns/python/${encodeURIComponent(version)}?minimum_supported=${minimumSupported}`,
      (value) => decodeContract("PythonCampaignPreview", value),
      options,
    ),
    dependencyGroupCampaign: (group, options) => readRequest(
      `/fleet/campaigns/group/${encodeURIComponent(group)}`,
      (value) => decodeContract("DependencyGroupCampaignPreview", value),
      options,
    ),
    workflows: (options) => readRequest("/workflows", (value) => decodeContract("WorkflowCatalog", value), options),
    dailyHealthTemplate: (options) => readRequest("/workflows/templates/daily-health", (value) => decodeContract("WorkflowCreate", value), options),
    createWorkflow: (workflow) => writeWithBody(
      mutations, "workflows", "/workflows", "POST", "WorkflowCreate", workflow, (value) => decodeContract("WorkflowDefinition", value),
    ),
    updateWorkflow: (workflowId, workflow) => writeWithBody(
      mutations,
      "workflows",
      `/workflows/${encodeURIComponent(workflowId)}`,
      "PUT",
      "WorkflowCreate",
      workflow,
      (value) => decodeContract("WorkflowDefinition", value),
    ),
    deleteWorkflow: (workflowId) => writeVoid(
      mutations,
      "workflows",
      `/workflows/${encodeURIComponent(workflowId)}`,
    ),
    startWorkflow: (workflowId) => writeRequest(
      mutations,
      "workflows",
      `/workflows/${encodeURIComponent(workflowId)}/runs`,
      "POST",
      (value) => decodeContract("WorkflowExecution", value),
    ),
    fleetCommands: (options) => readRequest("/fleet/recipes", (value) => decodeContract("FleetCommandCenter", value), options),
    fleetSecurity: (options) => readRequest("/fleet/security", (value) => decodeContract("FleetSecuritySummary", value), options),
    fleetSbom: (runId, options) => readRequest(`/fleet/security/sbom/${encodeURIComponent(runId)}`, (value) => decodeContract("FleetSbomBundle", value), options),
    adoptUvPreview: (options) => readRequest("/fleet/adopt-uv", (value) => decodeContract("AdoptUvPreview", value), options),
    startFleetRun: (action, options) => startFleetRun(mutations, action, options),
    fleetRunEvents: (runId, after, options) => readRequest(
      `/fleet/runs/${encodeURIComponent(runId)}/events?after=${after}`,
      (value) => decodeContract("FleetRunEventBatch", value),
      options,
    ),
    cancelFleetRun: (runId) => writeRequest(
      mutations,
      "fleet-run",
      `/fleet/runs/${encodeURIComponent(runId)}/cancel`,
      "POST",
      (value) => decodeContract("FleetRunState", value),
    ),
    excludeRepository: (repository, reason) => {
      const body = reason === undefined ? { repository } : { repository, reason };
      return writeWithBody(
        mutations, "repositories", "/repositories/exclude", "POST", "ExcludeRepositoryRequest", body,
        (value) => decodeContract("RepositoryCatalogEntry", value),
      );
    },
    includeRepository: (repository) => writeWithBody(
      mutations, "repositories", "/repositories/include", "POST", "IncludeRepositoryRequest", { repository },
      (value) => decodeContract("RepositoryCatalogEntry", value),
    ),
    locations: (options) => readRequest("/locations", (value) => decodeContract("LocationsResponse", value), options),
    browse: (path, options) => readRequest(
      `/filesystem/browse${path === undefined ? "" : `?path=${encodeURIComponent(path)}`}`,
      (value) => decodeContract("BrowseResponse", value),
      options,
    ),
    addLocation: (path) => writeWithBody(
      mutations, "locations", "/locations", "POST", "LocationRequest", { path }, (value) => decodeContract("LocationsResponse", value),
    ),
    removeLocation: (path) => writeWithBody(
      mutations, "locations", "/locations", "DELETE", "LocationRequest", { path }, (value) => decodeContract("LocationsResponse", value),
    ),
    recoveryStatus: (options) => readRequest(
      "/recovery",
      (value) => decodeContract("RecoveryStatus", value),
      options,
    ),
    reconcileDirectAttempt: (operationId) => writeRequest(
      mutations,
      "recovery",
      `/recovery/direct-attempts/${encodeURIComponent(operationId)}/reconcile`,
      "POST",
      (value) => decodeContract("DirectOperationAttempt", value),
    ),
    acknowledgeDirectAttempt: (operationId, note) => writeWithBody(
      mutations,
      "recovery",
      `/recovery/direct-attempts/${encodeURIComponent(operationId)}/acknowledge`,
      "POST",
      "RecoveryAcknowledgeRequest",
      { note },
      (value) => decodeContract("DirectOperationAttempt", value),
    ),
  };
}

function startFleetRun(
  mutations: MutationController,
  action: OperationAction,
  options?: FleetRunOptions,
): Promise<WriteCommandResult<FleetRunState>> {
  const body = {
    action,
    target: options?.target ?? null,
    repository_ids: options?.repositoryIds ?? null,
  };
  return writeWithBody(
    mutations, "fleet-run", "/fleet/runs", "POST", "FleetRunRequest", body, (value) => decodeContract("FleetRunState", value),
  );
}
