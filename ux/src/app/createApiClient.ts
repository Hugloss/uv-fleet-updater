import { appDiagnosticStore } from "@/app/diagnostics/appDiagnosticStore";
import { ApiError, ApiUnavailableError } from "@/domain/api/ApiError";
import { assertContract, decodeContract, decodeContractArray, type ApiContractName } from "@/domain/api/contracts";
import type { ApiClient, FleetRunOptions, ReadRequestOptions } from "@/domain/api/ApiClient";
import type { FleetRunState, OperationAction } from "@/domain/api/models";
import { MutationBusyError, MutationSupersededError, type MutationController, type MutationScope } from "@/domain/concurrency/MutationController";
import type { WriteCommandResult } from "@/domain/mutations/WriteCommandResult";

const API_ROOT = "/api";
const REQUEST_TIMEOUT_MS = 10_000;
const READ_RETRY_DELAYS_MS = [250, 750] as const;

type Decoder<Result> = (value: unknown) => Result;

export function createApiClient(mutations: MutationController): ApiClient {
  return {
    health: (options) => read("/health", (value) => decodeContract("SystemHealth", value), options),
    privacy: (options) => read("/privacy", (value) => decodeContract("PrivacyResponse", value), options),
    fleet: (options) => read("/fleet", (value) => decodeContract("FleetSnapshot", value), options),
    capabilities: (options) => read("/capabilities", (value) => decodeContractArray("CapabilityInfo", value), options),
    fleetRunHistory: (beforeRevision, limit = 12, options) => {
      const params = new URLSearchParams({ limit: String(limit) });
      if (beforeRevision !== undefined) params.set("before_revision", String(beforeRevision));
      return read(`/fleet/runs?${params.toString()}`, (value) => decodeContract("FleetRunHistoryPage", value), options);
    },
    fleetRunDetail: (runId, options) => read(`/fleet/runs/${encodeURIComponent(runId)}`, (value) => decodeContract("FleetRunDetail", value), options),
    dependencyCampaign: (packageName, options) => read(
      `/fleet/campaigns/dependency/${encodeURIComponent(packageName)}`,
      (value) => decodeContract("DependencyCampaignPreview", value),
      options,
    ),
    pythonCampaign: (version, minimumSupported = false, options) => read(
      `/fleet/campaigns/python/${encodeURIComponent(version)}?minimum_supported=${minimumSupported}`,
      (value) => decodeContract("PythonCampaignPreview", value),
      options,
    ),
    dependencyGroupCampaign: (group, options) => read(
      `/fleet/campaigns/group/${encodeURIComponent(group)}`,
      (value) => decodeContract("DependencyGroupCampaignPreview", value),
      options,
    ),
    workflows: (options) => read("/workflows", (value) => decodeContract("WorkflowCatalog", value), options),
    dailyHealthTemplate: (options) => read("/workflows/templates/daily-health", (value) => decodeContract("WorkflowCreate", value), options),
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
      "DELETE",
    ),
    startWorkflow: (workflowId) => write(
      mutations,
      "workflows",
      `/workflows/${encodeURIComponent(workflowId)}/runs`,
      "POST",
      () => request(`/workflows/${encodeURIComponent(workflowId)}/runs`, (value) => decodeContract("WorkflowExecution", value), { method: "POST" }),
    ),
    fleetCommands: (options) => read("/fleet/recipes", (value) => decodeContract("FleetCommandCenter", value), options),
    fleetSecurity: (options) => read("/fleet/security", (value) => decodeContract("FleetSecuritySummary", value), options),
    fleetSbom: (runId, options) => read(`/fleet/security/sbom/${encodeURIComponent(runId)}`, (value) => decodeContract("FleetSbomBundle", value), options),
    adoptUvPreview: (options) => read("/fleet/adopt-uv", (value) => decodeContract("AdoptUvPreview", value), options),
    startFleetRun: (action, options) => startFleetRun(mutations, action, options),
    fleetRunEvents: (runId, after, options) => read(
      `/fleet/runs/${encodeURIComponent(runId)}/events?after=${after}`,
      (value) => decodeContract("FleetRunEventBatch", value),
      options,
    ),
    cancelFleetRun: (runId) => write(
      mutations,
      "fleet-run",
      `/fleet/runs/${encodeURIComponent(runId)}/cancel`,
      "POST",
      () => request(`/fleet/runs/${encodeURIComponent(runId)}/cancel`, (value) => decodeContract("FleetRunState", value), { method: "POST" }),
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
    locations: (options) => read("/locations", (value) => decodeContract("LocationsResponse", value), options),
    browse: (path, options) => read(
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

function writeWithBody<Result>(
  mutations: MutationController,
  scope: MutationScope,
  url: string,
  method: "POST" | "PUT" | "DELETE",
  requestContract: ApiContractName,
  body: unknown,
  decode: Decoder<Result>,
): Promise<WriteCommandResult<Result>> {
  return write(mutations, scope, url, method, async () => {
    assertContract(requestContract, body);
    return request(url, decode, { method, body: JSON.stringify(body) });
  });
}

function writeVoid(
  mutations: MutationController,
  scope: MutationScope,
  url: string,
  method: "DELETE",
): Promise<WriteCommandResult<void>> {
  return write(mutations, scope, url, method, () => requestVoid(url, { method }));
}

async function write<Result>(
  mutations: MutationController,
  scope: MutationScope,
  url: string,
  method: "POST" | "PUT" | "DELETE",
  command: () => Promise<Result>,
): Promise<WriteCommandResult<Result>> {
  try {
    const execution = await mutations.execute(scope, command);
    return {
      outcome: "saved",
      value: execution.value,
      causalityRevision: execution.causalityRevision,
    };
  } catch (error) {
    if (error instanceof MutationSupersededError) return { outcome: "superseded", scope: error.scope };
    const diagnostic = appDiagnosticStore.record({
      source: `${method} ${url}`,
      error,
      scope,
      causalityRevision: mutations.causality.current(),
    });
    if (isStaleWrite(error)) return { outcome: "stale", diagnosticId: diagnostic.id };
    return { outcome: "write-error", diagnosticId: diagnostic.id, recoverable: isRecoverableWrite(error) };
  }
}

function read<Result>(url: string, decode: Decoder<Result>, options?: ReadRequestOptions): Promise<Result> {
  return request(url, decode, options?.signal === undefined ? {} : { signal: options.signal });
}

async function request<Result>(url: string, decode: Decoder<Result>, init: RequestInit = {}): Promise<Result> {
  const method = (init.method ?? "GET").toUpperCase();
  const retryDelays = method === "GET" ? READ_RETRY_DELAYS_MS : [];
  for (let attempt = 0; ; attempt += 1) {
    try {
      return await requestOnce(url, decode, init);
    } catch (error) {
      if (!(error instanceof ApiUnavailableError)) throw error;
      const retryDelay = retryDelays[attempt];
      if (retryDelay === undefined) throw error;
      await delay(retryDelay);
    }
  }
}

async function requestVoid(url: string, init: RequestInit): Promise<void> {
  await requestRaw(url, init, true);
}

async function requestOnce<Result>(url: string, decode: Decoder<Result>, init: RequestInit): Promise<Result> {
  const response = await requestRaw(url, init, false);
  const raw = await response.text();
  return decode(parseJson(raw));
}

async function requestRaw(url: string, init: RequestInit, allowNoContent: boolean): Promise<Response> {
  const externalSignal = init.signal;
  const controller = new AbortController();
  const abortFromCaller = () => controller.abort();
  externalSignal?.addEventListener("abort", abortFromCaller, { once: true });
  const timeout = window.setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  try {
    const response = await fetch(`${API_ROOT}${url}`, {
      headers: { "Content-Type": "application/json" },
      ...init,
      signal: controller.signal,
    });
    if (!response.ok) throw await responseError(response);
    if (!allowNoContent && response.status === 204) throw new ApiError("Expected response payload", 204, "INVALID_API_CONTRACT");
    return response;
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (error instanceof DOMException && error.name === "AbortError") {
      if (externalSignal?.aborted) throw error;
      throw new ApiUnavailableError("UV Fleet backend did not respond in time", "BACKEND_TIMEOUT");
    }
    throw new ApiUnavailableError("UV Fleet backend is unavailable");
  } finally {
    externalSignal?.removeEventListener("abort", abortFromCaller);
    window.clearTimeout(timeout);
  }
}

async function responseError(response: Response): Promise<ApiError> {
  const raw = await response.text();
  const payload = decodeContract("ApiErrorResponse", parseJson(raw));
  return new ApiError(
    payload.message,
    response.status,
    payload.code,
    payload.retryable ?? false,
    payload.details ?? {},
    payload.request_id ?? response.headers.get("x-request-id"),
  );
}

function parseJson(raw: string): unknown {
  try {
    return JSON.parse(raw) as unknown;
  } catch {
    throw new ApiError("Backend returned invalid JSON", 0, "INVALID_API_CONTRACT");
  }
}

function isStaleWrite(error: unknown): boolean {
  return error instanceof ApiError && error.status === 409 && !error.retryable;
}

function isRecoverableWrite(error: unknown): boolean {
  return error instanceof MutationBusyError || (error instanceof ApiError && error.retryable);
}

function delay(milliseconds: number): Promise<void> {
  return new Promise((resolve) => window.setTimeout(resolve, milliseconds));
}
