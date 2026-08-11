import type {
  AdoptUvPreview,
  BrowseResult,
  CapabilityInfo,
  DependencyCampaignPreview,
  DependencyGroupCampaignPreview,
  FleetCommandCenter,
  FleetRunDetail,
  FleetRunEventBatch,
  FleetRunHistoryPage,
  FleetRunState,
  FleetSbomBundle,
  FleetSecuritySummary,
  FleetSnapshot,
  LocationsResponse,
  OperationAction,
  OperationTarget,
  PrivacyStatus,
  PythonCampaignPreview,
  RepositoryCatalogEntry,
  SystemHealth,
  WorkflowCatalog,
  WorkflowCreate,
  WorkflowDefinition,
  WorkflowExecution,
  RecoveryStatus,
  DirectOperationAttempt,
} from "@/domain/api/models";
import type { WriteCommandResult } from "@/domain/mutations/WriteCommandResult";

export interface ReadRequestOptions {
  readonly signal?: AbortSignal;
}

export interface FleetRunOptions {
  target?: OperationTarget | null;
  repositoryIds?: string[];
}

export interface ApiClient {
  health(options?: ReadRequestOptions): Promise<SystemHealth>;
  privacy(options?: ReadRequestOptions): Promise<PrivacyStatus>;
  fleet(options?: ReadRequestOptions): Promise<FleetSnapshot>;
  capabilities(options?: ReadRequestOptions): Promise<CapabilityInfo[]>;
  fleetRunHistory(beforeRevision?: number, limit?: number, options?: ReadRequestOptions): Promise<FleetRunHistoryPage>;
  fleetRunDetail(runId: string, options?: ReadRequestOptions): Promise<FleetRunDetail>;
  dependencyCampaign(packageName: string, options?: ReadRequestOptions): Promise<DependencyCampaignPreview>;
  pythonCampaign(version: string, minimumSupported?: boolean, options?: ReadRequestOptions): Promise<PythonCampaignPreview>;
  dependencyGroupCampaign(group: string, options?: ReadRequestOptions): Promise<DependencyGroupCampaignPreview>;
  workflows(options?: ReadRequestOptions): Promise<WorkflowCatalog>;
  dailyHealthTemplate(options?: ReadRequestOptions): Promise<WorkflowCreate>;
  createWorkflow(workflow: WorkflowCreate): Promise<WriteCommandResult<WorkflowDefinition>>;
  updateWorkflow(workflowId: string, workflow: WorkflowCreate): Promise<WriteCommandResult<WorkflowDefinition>>;
  deleteWorkflow(workflowId: string): Promise<WriteCommandResult<void>>;
  startWorkflow(workflowId: string): Promise<WriteCommandResult<WorkflowExecution>>;
  fleetCommands(options?: ReadRequestOptions): Promise<FleetCommandCenter>;
  fleetSecurity(options?: ReadRequestOptions): Promise<FleetSecuritySummary>;
  fleetSbom(runId: string, options?: ReadRequestOptions): Promise<FleetSbomBundle>;
  adoptUvPreview(options?: ReadRequestOptions): Promise<AdoptUvPreview>;
  startFleetRun(action: OperationAction, options?: FleetRunOptions): Promise<WriteCommandResult<FleetRunState>>;
  fleetRunEvents(runId: string, after: number, options?: ReadRequestOptions): Promise<FleetRunEventBatch>;
  cancelFleetRun(runId: string): Promise<WriteCommandResult<FleetRunState>>;
  excludeRepository(repository: string, reason?: string): Promise<WriteCommandResult<RepositoryCatalogEntry>>;
  includeRepository(repository: string): Promise<WriteCommandResult<RepositoryCatalogEntry>>;
  locations(options?: ReadRequestOptions): Promise<LocationsResponse>;
  browse(path?: string, options?: ReadRequestOptions): Promise<BrowseResult>;
  addLocation(path: string): Promise<WriteCommandResult<LocationsResponse>>;
  removeLocation(path: string): Promise<WriteCommandResult<LocationsResponse>>;
  recoveryStatus(options?: ReadRequestOptions): Promise<RecoveryStatus>;
  reconcileDirectAttempt(operationId: string): Promise<WriteCommandResult<DirectOperationAttempt>>;
  acknowledgeDirectAttempt(operationId: string, note: string): Promise<WriteCommandResult<DirectOperationAttempt>>;
}
