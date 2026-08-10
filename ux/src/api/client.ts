import type {
  BrowseResult,
  FleetRunDetail,
  FleetRunEventBatch,
  FleetRunHistoryPage,
  FleetRunState,
  FleetSnapshot,
  DependencyCampaignPreview,
  OperationTarget,
  FleetCommandCenter,
  FleetSecuritySummary,
  FleetSbomBundle,
  AdoptUvPreview,
  CapabilityDescriptor,
  DependencyGroupCampaignPreview,
  PythonCampaignPreview,
  WorkflowCatalog,
  WorkflowCreate,
  WorkflowDefinition,
  WorkflowExecution,
  OperationAction,
  PrivacyStatus,
  RepositoryCatalogEntry,
  SystemHealth,
} from "@/api/models";

const API_ROOT = "/api";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_ROOT}${url}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!response.ok) {
    const message = await response.text();
    throw new ApiError(message || `Request failed with ${response.status}`, response.status);
  }
  return (await response.json()) as T;
}

export const api = {
  health: () => request<SystemHealth>("/health"),
  privacy: () => request<PrivacyStatus>("/privacy"),
  fleet: () => request<FleetSnapshot>("/fleet"),
  capabilities: () => request<CapabilityDescriptor[]>("/capabilities"),
  fleetRunHistory: (beforeRevision?: number, limit = 12) => {
    const params = new URLSearchParams({ limit: String(limit) });
    if (beforeRevision !== undefined) params.set("before_revision", String(beforeRevision));
    return request<FleetRunHistoryPage>(`/fleet/runs?${params.toString()}`);
  },
  fleetRunDetail: (runId: string) =>
    request<FleetRunDetail>(`/fleet/runs/${encodeURIComponent(runId)}`),
  dependencyCampaign: (packageName: string) =>
    request<DependencyCampaignPreview>(`/fleet/campaigns/dependency/${encodeURIComponent(packageName)}`),
  pythonCampaign: (version: string, minimumSupported = false) =>
    request<PythonCampaignPreview>(`/fleet/campaigns/python/${encodeURIComponent(version)}?minimum_supported=${minimumSupported}`),
  dependencyGroupCampaign: (group: string) =>
    request<DependencyGroupCampaignPreview>(`/fleet/campaigns/group/${encodeURIComponent(group)}`),
  workflows: () => request<WorkflowCatalog>("/workflows"),
  dailyHealthTemplate: () => request<WorkflowCreate>("/workflows/templates/daily-health"),
  createWorkflow: (workflow: WorkflowCreate) =>
    request<WorkflowDefinition>("/workflows", { method: "POST", body: JSON.stringify(workflow) }),
  updateWorkflow: (workflowId: string, workflow: WorkflowCreate) =>
    request<WorkflowDefinition>(`/workflows/${encodeURIComponent(workflowId)}`, { method: "PUT", body: JSON.stringify(workflow) }),
  deleteWorkflow: (workflowId: string) =>
    fetch(`${API_ROOT}/workflows/${encodeURIComponent(workflowId)}`, { method: "DELETE" }),
  startWorkflow: (workflowId: string) =>
    request<WorkflowExecution>(`/workflows/${encodeURIComponent(workflowId)}/runs`, { method: "POST" }),
  fleetCommands: () => request<FleetCommandCenter>("/fleet/recipes"),
  fleetSecurity: () => request<FleetSecuritySummary>("/fleet/security"),
  fleetSbom: (runId: string) => request<FleetSbomBundle>(`/fleet/security/sbom/${encodeURIComponent(runId)}`),
  adoptUvPreview: () => request<AdoptUvPreview>("/fleet/adopt-uv"),
  startFleetRun: (
    action: OperationAction,
    options?: { target?: OperationTarget | null; repositoryIds?: string[] },
  ) =>
    request<FleetRunState>("/fleet/runs", {
      method: "POST",
      body: JSON.stringify({
        action,
        target: options?.target ?? null,
        repository_ids: options?.repositoryIds ?? null,
      }),
    }),
  fleetRunEvents: (runId: string, after: number) =>
    request<FleetRunEventBatch>(`/fleet/runs/${encodeURIComponent(runId)}/events?after=${after}`),
  cancelFleetRun: (runId: string) =>
    request<FleetRunState>(`/fleet/runs/${encodeURIComponent(runId)}/cancel`, { method: "POST" }),
  excludeRepository: (repository: string, reason?: string) =>
    request<RepositoryCatalogEntry>("/repositories/exclude", {
      method: "POST",
      body: JSON.stringify(reason === undefined ? { repository } : { repository, reason }),
    }),
  includeRepository: (repository: string) =>
    request<RepositoryCatalogEntry>("/repositories/include", {
      method: "POST",
      body: JSON.stringify({ repository }),
    }),
  locations: () => request<{ locations: string[] }>("/locations"),
  browse: (path?: string) => {
    const query = path ? `?path=${encodeURIComponent(path)}` : "";
    return request<BrowseResult>(`/filesystem/browse${query}`);
  },
  addLocation: (path: string) =>
    request<{ locations: string[] }>("/locations", {
      method: "POST",
      body: JSON.stringify({ path }),
    }),
  removeLocation: (path: string) =>
    request<{ locations: string[] }>("/locations", {
      method: "DELETE",
      body: JSON.stringify({ path }),
    }),
};
