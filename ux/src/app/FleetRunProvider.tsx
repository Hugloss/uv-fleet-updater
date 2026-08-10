import { createContext, type Context, type ReactNode, useCallback, useContext, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { useApiClient, useReadController, useReportMutationResult, useSetMutationIdentity } from "@/app/ApiClientProvider";
import { useAppBootstrap } from "@/app/bootstrap/AppBootstrapProvider";
import { recordReadFailure } from "@/app/reads/recordReadFailure";
import { FleetRunEventType } from "@/domain/api/generated/enums";
import type { ApiClient, FleetRunOptions } from "@/domain/api/ApiClient";
import type { FleetRunDetail, FleetRunState, OperationAction } from "@/domain/api/models";
import type { ReadController } from "@/domain/concurrency/ReadController";
import { isFleetRunTerminal, runPollDelay } from "@/domain/fleet/runLifecycle";
import type { WriteCommandResult } from "@/domain/mutations/WriteCommandResult";

const RUN_POLL_MS = 400;

interface FleetRunStatusValue {
  activeRun: FleetRunState | null;
  recentRunDetail: FleetRunDetail | null;
  error: string | null;
}

interface FleetRunActionsValue {
  runFleet(action: OperationAction, options?: FleetRunOptions): Promise<WriteCommandResult<FleetRunState>>;
  cancelFleet(): Promise<WriteCommandResult<FleetRunState> | null>;
}

const StatusContext = createContext<FleetRunStatusValue | null>(null);
const ActionsContext = createContext<FleetRunActionsValue | null>(null);
const RevisionContext = createContext<number | null>(null);

export function FleetRunProvider({ children }: { children: ReactNode }) {
  const client = useApiClient();
  const reads = useReadController();
  const bootstrap = useAppBootstrap();
  const reportMutationResult = useReportMutationResult("fleet-run");
  const setMutationIdentity = useSetMutationIdentity("fleet-run");
  const { t } = useTranslation();
  const [activeRun, setActiveRun] = useState<FleetRunState | null>(null);
  const [recentRunDetail, setRecentRunDetail] = useState<FleetRunDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [revision, setRevision] = useState(0);
  const watchedRun = useRef<string | null>(null);

  useEffect(() => {
    if (bootstrap.state.status !== "boot-ready") return;
    setActiveRun(bootstrap.state.fleet.active_fleet_run?.run ?? null);
    setRecentRunDetail(bootstrap.state.fleet.active_fleet_run ?? null);
  }, [bootstrap.state]);

  const runFleet = useCallback(async (action: OperationAction, options?: FleetRunOptions) => {
    setMutationIdentity(`${action}:${(options?.repositoryIds ?? []).join(",")}`);
    const result = await client.startFleetRun(action, options);
    reportMutationResult(result);
    if (result.outcome === "saved" || result.outcome === "saved-refresh-required") {
      const run = result.value;
      setActiveRun(run);
      setRecentRunDetail(null);
      setRevision((value) => value + 1);
      setError(null);
      void loadRunDetail(client, reads, run.fleet_run_id, t("errors.runDetail"), setRecentRunDetail);
    }
    return result;
  }, [client, reads, reportMutationResult, setMutationIdentity, t]);

  const cancelFleet = useCallback(async () => {
    const runId = activeRun?.fleet_run_id;
    if (runId === undefined) return null;
    setMutationIdentity(runId);
    const result = await client.cancelFleetRun(runId);
    reportMutationResult(result);
    if (result.outcome === "saved" || result.outcome === "saved-refresh-required") {
      setActiveRun(result.value);
      setError(null);
    }
    return result;
  }, [activeRun?.fleet_run_id, client, reportMutationResult, setMutationIdentity]);

  useEffect(() => {
    const runId = activeRun?.fleet_run_id;
    if (runId === undefined || watchedRun.current === runId) return;
    watchedRun.current = runId;
    const stop = watchRun(client, reads, runId, t("errors.operationProgress"), {
      onBatch: (run) => setActiveRun(run),
      onProgress: () => setRevision((value) => value + 1),
      onDetail: setRecentRunDetail,
      onError: () => setError(t("errors.operationProgress")),
      onHealthy: () => setError(null),
      onTerminal: () => {
        setActiveRun(null);
        watchedRun.current = null;
      },
    });
    return () => {
      stop();
      if (watchedRun.current === runId) watchedRun.current = null;
    };
  }, [activeRun?.fleet_run_id, client, reads, t]);

  return (
    <StatusContext.Provider value={{ activeRun, recentRunDetail, error }}>
      <ActionsContext.Provider value={{ runFleet, cancelFleet }}>
        <RevisionContext.Provider value={revision}>{children}</RevisionContext.Provider>
      </ActionsContext.Provider>
    </StatusContext.Provider>
  );
}

export function useFleetRunStatus(): FleetRunStatusValue {
  return requireContext(StatusContext, "FleetRunProvider status");
}

export function useFleetRunActions(): FleetRunActionsValue {
  return requireContext(ActionsContext, "FleetRunProvider actions");
}

export function useFleetRunRevision(): number {
  return requireContext(RevisionContext, "FleetRunProvider revision");
}

interface WatchCallbacks {
  onBatch(run: FleetRunState): void;
  onProgress(): void;
  onDetail(detail: FleetRunDetail): void;
  onError(): void;
  onHealthy(): void;
  onTerminal(): void;
}

function watchRun(client: ApiClient, reads: ReadController, runId: string, errorMessage: string, callbacks: WatchCallbacks): () => void {
  let stopped = false;
  let sequence = 0;
  let failures = 0;
  let timer: number | undefined;

  const poll = async (): Promise<void> => {
    try {
      const execution = await reads.execute(
        "fleet-run-events",
        runId,
        (signal) => client.fleetRunEvents(runId, sequence, { signal }),
      );
      if (stopped || execution.outcome === "superseded") return;
      const batch = execution.value;
      sequence = batch.next_sequence;
      failures = 0;
      callbacks.onHealthy();
      callbacks.onBatch(batch.run);
      const repositoryCompleted = batch.events.some((event) => event.event_type === FleetRunEventType.REPOSITORY_COMPLETED);
      const terminal = isFleetRunTerminal(batch.run);
      if (repositoryCompleted || terminal) {
        callbacks.onProgress();
        void loadRunDetail(client, reads, runId, errorMessage, callbacks.onDetail);
      }
      if (terminal) callbacks.onTerminal();
      else timer = window.setTimeout(() => void poll(), RUN_POLL_MS);
    } catch (readError) {
      if (stopped) return;
      recordReadFailure(`GET /fleet/runs/${runId}/events`, readError, errorMessage);
      failures += 1;
      callbacks.onError();
      timer = window.setTimeout(() => void poll(), runPollDelay(failures, RUN_POLL_MS));
    }
  };

  void poll();
  return () => {
    stopped = true;
    reads.invalidate("fleet-run-events");
    reads.invalidate("fleet-run-detail");
    if (timer !== undefined) window.clearTimeout(timer);
  };
}

async function loadRunDetail(
  client: ApiClient,
  reads: ReadController,
  runId: string,
  errorMessage: string,
  accept: (detail: FleetRunDetail) => void,
): Promise<void> {
  try {
    const execution = await reads.execute("fleet-run-detail", runId, (signal) => client.fleetRunDetail(runId, { signal }));
    if (execution.outcome === "accepted") accept(execution.value);
  } catch (error) {
    recordReadFailure(`GET /fleet/runs/${runId}`, error, errorMessage);
  }
}

function requireContext<Value>(context: Context<Value | null>, name: string): Value {
  const value = useContext(context);
  if (value === null) throw new Error(`${name} is missing`);
  return value;
}
