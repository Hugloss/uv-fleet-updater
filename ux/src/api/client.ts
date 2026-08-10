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
const REQUEST_TIMEOUT_MS = 10_000;
const READ_RETRY_DELAYS_MS = [250, 750];

type ApiProblem = {
  code?: unknown;
  message?: unknown;
  retryable?: unknown;
  details?: unknown;
};

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code = "REQUEST_FAILED",
    readonly retryable = false,
    readonly details: Record<string, unknown> = {},
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export class ApiUnavailableError extends ApiError {
  constructor(message: string, code = "BACKEND_UNAVAILABLE") {
    super(message, 0, code, true);
    this.name = "ApiUnavailableError";
  }
}

async function request<T>(url: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method ?? "GET").toUpperCase();
  const retryDelays = method === "GET" ? READ_RETRY_DELAYS_MS : [];
  for (let attempt = 0; ; attempt += 1) {
    try {
      return await requestOnce<T>(url, init);
    } catch (error) {
      if (!(error instanceof ApiUnavailableError)) throw error;
      const retryDelay = retryDelays[attempt];
      if (retryDelay === undefined) throw error;
      await delay(retryDelay);
    }
  }
}

async function requestOnce<T>(url: string, init: RequestInit): Promise<T> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  try {
    const response = await fetch(`${API_ROOT}${url}`, {
      headers: { "Content-Type": "application/json" },
      ...init,
      signal: controller.signal,
    });
    if (!response.ok) throw await responseError(response);
    if (response.status === 204) return undefined as T;
    return (await response.json()) as T;
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiUnavailableError("UV Fleet backend did not respond in time", "BACKEND_TIMEOUT");
    }
    throw new ApiUnavailableError("UV Fleet backend is unavailable");
  } finally {
    window.clearTimeout(timeout);
  }
}

async function responseError(response: Response): Promise<ApiError> {
  const raw = await response.text();
  let payload: ApiProblem = {};
  try {
    payload = JSON.parse(raw) as ApiProblem;
  } catch {
    // Older/non-JSON server responses are reduced to the same typed client error.
  }
  const code = typeof payload.code === "string" ? payload.code : "REQUEST_FAILED";
  const message = typeof payload.message === "string" ? payload.message : raw || `Request failed with ${response.status}`;
  const retryable = payload.retryable === true;
  const details = isRecord(payload.details) ? payload.details : {};
  return new ApiError(message, response.status, code, retryable, details);
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function delay(milliseconds: number): Promise<void> {
  return new Promise((resolve) => window.setTimeout(resolve, milliseconds));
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
  fleetRunDetail: (runId: string) => request<FleetRunDetail>(`/fleet/runs/${encodeURIComponent(runId)}`),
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
    request<void>(`/workflows/${encodeURIComponent(workflowId)}`, { method: "DELETE" }),
  startWorkflow: (workflowId: string) =>
    request<WorkflowExecution>(`/workflows/${encodeURIComponent(workflowId)}/runs`, { method: "POST" }),
  fleetCommands: () => request<FleetCommandCenter>("/fleet/recipes"),
  fleetSecurity: () => request<FleetSecuritySummary>("/fleet/security"),
  fleetSbom: (runId: string) => request<FleetSbomBundle>(`/fleet/security/sbom/${encodeURIComponent(runId)}`),
  adoptUvPreview: () => request<AdoptUvPreview>("/fleet/adopt-uv"),
  startFleetRun: (action: OperationAction, options?: { target?: OperationTarget | null; repositoryIds?: string[] }) =>
    request<FleetRunState>("/fleet/runs", {
      method: "POST",
      body: JSON.stringify({ action, target: options?.target ?? null, repository_ids: options?.repositoryIds ?? null }),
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
    request<RepositoryCatalogEntry>("/repositories/include", { method: "POST", body: JSON.stringify({ repository }) }),
  locations: () => request<{ locations: string[] }>("/locations"),
  browse: (path?: string) => request<BrowseResult>(`/filesystem/browse${path ? `?path=${encodeURIComponent(path)}` : ""}`),
  addLocation: (path: string) => request<{ locations: string[] }>("/locations", { method: "POST", body: JSON.stringify({ path }) }),
  removeLocation: (path: string) => request<{ locations: string[] }>("/locations", { method: "DELETE", body: JSON.stringify({ path }) }),
};
