import type { ApiClient, ReadRequestOptions } from "@/domain/api/ApiClient";
import { RuntimeSafetyStatus, SystemHealthStatus } from "@/domain/api/generated/enums";
import type {
  BrowseResult,
  FleetSnapshot,
  LocationsResponse,
  PrivacyStatus,
  SystemHealth,
  RecoveryStatus,
  DirectOperationAttempt,
} from "@/domain/api/models";
import type { WriteCommandResult } from "@/domain/mutations/WriteCommandResult";

export interface InMemoryApiState {
  locations: string[];
  browsePath: string;
  fleetReads: number;
}

export interface InMemoryApiSeed {
  locations?: string[];
  browsePath?: string;
  fleet?: FleetSnapshot;
}

type QueuedFleetRead =
  | { readonly outcome: "fixture-snapshot"; readonly snapshot: FleetSnapshot; readonly delayMs: number }
  | { readonly outcome: "fixture-error"; readonly error: Error; readonly delayMs: number };

const EMPTY_FLEET: FleetSnapshot = {
  attention: { action_required: 0, groups: [], healthy: 0 },
  provenance: {
    generated_at: "2026-08-10T12:00:00Z",
    journal_revision: 1,
    snapshot_id: "service-free-fixture",
    durable_revision: 1,
  },
  repositories: [],
  summary: { discovered: 0, excluded: 0, included: 0, needs_attention: 0, ready_for_update: 0 },
};

const HEALTH: SystemHealth = {
  status: SystemHealthStatus.READY,
  tools: [],
  background_failures: [],
  runtime_safety: { status: RuntimeSafetyStatus.PROVEN_SAFE, checked_at: "2026-08-10T12:00:00Z", findings: [], effects_allowed: true },
};
const PRIVACY: PrivacyStatus = {
  local_database_file: "/tmp/uv-fleet-fixture.db",
  local_database_storage: true,
  loopback_only: true,
  mode: "LOCAL_ONLY",
  persistent_repository_state: true,
  source_upload: false,
  telemetry: false,
};

export class InMemoryApiClient implements ApiClient {
  readonly state: InMemoryApiState;
  private fleetSnapshot: FleetSnapshot;
  private readonly fleetQueue: QueuedFleetRead[] = [];
  private causalityRevision = 0;

  constructor(seed: InMemoryApiSeed = {}) {
    this.state = {
      locations: [...(seed.locations ?? ["/workspace/base"])],
      browsePath: seed.browsePath ?? "/workspace/new",
      fleetReads: 0,
    };
    this.fleetSnapshot = seed.fleet ?? EMPTY_FLEET;
  }

  queueFleetRead(snapshot: FleetSnapshot, delayMs = 0): void {
    this.fleetQueue.push({ outcome: "fixture-snapshot", snapshot, delayMs });
  }

  queueFleetFailure(message: string, delayMs = 0): void {
    this.fleetQueue.push({ outcome: "fixture-error", error: new Error(message), delayMs });
  }

  async health(options?: ReadRequestOptions): Promise<SystemHealth> {
    await interruptibleDelay(0, options?.signal);
    return HEALTH;
  }

  async privacy(options?: ReadRequestOptions): Promise<PrivacyStatus> {
    await interruptibleDelay(0, options?.signal);
    return PRIVACY;
  }

  async fleet(options?: ReadRequestOptions): Promise<FleetSnapshot> {
    this.state.fleetReads += 1;
    const queued = this.fleetQueue.shift();
    if (queued !== undefined) {
      await interruptibleDelay(queued.delayMs, options?.signal);
      if (queued.outcome === "fixture-error") throw queued.error;
      this.fleetSnapshot = queued.snapshot;
    } else {
      await interruptibleDelay(0, options?.signal);
    }
    return this.fleetSnapshot;
  }

  capabilities(): Promise<never> { return unsupported("capabilities"); }
  fleetRunHistory(): Promise<never> { return unsupported("fleetRunHistory"); }
  fleetRunDetail(): Promise<never> { return unsupported("fleetRunDetail"); }
  dependencyCampaign(): Promise<never> { return unsupported("dependencyCampaign"); }
  pythonCampaign(): Promise<never> { return unsupported("pythonCampaign"); }
  dependencyGroupCampaign(): Promise<never> { return unsupported("dependencyGroupCampaign"); }
  workflows(): Promise<never> { return unsupported("workflows"); }
  dailyHealthTemplate(): Promise<never> { return unsupported("dailyHealthTemplate"); }
  createWorkflow(): Promise<never> { return unsupported("createWorkflow"); }
  updateWorkflow(): Promise<never> { return unsupported("updateWorkflow"); }
  deleteWorkflow(): Promise<never> { return unsupported("deleteWorkflow"); }
  startWorkflow(): Promise<never> { return unsupported("startWorkflow"); }
  fleetCommands(): Promise<never> { return unsupported("fleetCommands"); }
  fleetSecurity(): Promise<never> { return unsupported("fleetSecurity"); }
  fleetSbom(): Promise<never> { return unsupported("fleetSbom"); }
  adoptUvPreview(): Promise<never> { return unsupported("adoptUvPreview"); }
  startFleetRun(): Promise<never> { return unsupported("startFleetRun"); }
  fleetRunEvents(): Promise<never> { return unsupported("fleetRunEvents"); }
  cancelFleetRun(): Promise<never> { return unsupported("cancelFleetRun"); }
  excludeRepository(): Promise<never> { return unsupported("excludeRepository"); }
  includeRepository(): Promise<never> { return unsupported("includeRepository"); }
  recoveryStatus(): Promise<RecoveryStatus> { return unsupported("recoveryStatus"); }
  reconcileDirectAttempt(): Promise<WriteCommandResult<DirectOperationAttempt>> { return unsupported("reconcileDirectAttempt"); }
  acknowledgeDirectAttempt(): Promise<WriteCommandResult<DirectOperationAttempt>> { return unsupported("acknowledgeDirectAttempt"); }

  async locations(options?: ReadRequestOptions): Promise<LocationsResponse> {
    await interruptibleDelay(0, options?.signal);
    return { locations: [...this.state.locations] };
  }

  async browse(path?: string, options?: ReadRequestOptions): Promise<BrowseResult> {
    await interruptibleDelay(0, options?.signal);
    const current = path ?? this.state.browsePath;
    return { path: current, parent: "/workspace", directories: [`${current}/child`] };
  }

  async addLocation(path: string): Promise<WriteCommandResult<LocationsResponse>> {
    if (!this.state.locations.includes(path)) this.state.locations.push(path);
    return this.saved(await this.locations());
  }

  async removeLocation(path: string): Promise<WriteCommandResult<LocationsResponse>> {
    this.state.locations = this.state.locations.filter((item) => item !== path);
    return this.saved(await this.locations());
  }

  private saved<Value>(value: Value): WriteCommandResult<Value> {
    this.causalityRevision += 1;
    return { outcome: "saved", value, causalityRevision: this.causalityRevision };
  }
}

function unsupported(operation: string): Promise<never> {
  return Promise.reject(new Error(`Service-free fixture does not seed ${operation}`));
}

function interruptibleDelay(milliseconds: number, signal?: AbortSignal): Promise<void> {
  if (signal?.aborted) return Promise.reject(new DOMException("Read aborted", "AbortError"));
  return new Promise((resolve, reject) => {
    let timer = 0;
    const cleanup = () => signal?.removeEventListener("abort", abort);
    const abort = () => {
      window.clearTimeout(timer);
      cleanup();
      reject(new DOMException("Read aborted", "AbortError"));
    };
    timer = window.setTimeout(() => {
      cleanup();
      resolve();
    }, milliseconds);
    signal?.addEventListener("abort", abort, { once: true });
  });
}
