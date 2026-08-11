import { createContext, type Context, type ReactNode, useCallback, useContext, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { useApiClient, useReadController, useReportMutationResult, useSetMutationIdentity } from "@/app/ApiClientProvider";
import { useAppBootstrap } from "@/app/bootstrap/AppBootstrapProvider";
import type { FleetRunOptions } from "@/domain/api/ApiClient";
import type { FleetRunDetail, FleetRunState, OperationAction } from "@/domain/api/models";
import type { WriteCommandResult } from "@/domain/mutations/WriteCommandResult";
import { loadFleetRunDetail, watchFleetRun } from "@/app/fleetRun/watchFleetRun";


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
      void loadFleetRunDetail(client, reads, run.fleet_run_id, t("errors.runDetail"), setRecentRunDetail);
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
    const stop = watchFleetRun(client, reads, runId, t("errors.operationProgress"), {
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

function requireContext<Value>(context: Context<Value | null>, name: string): Value {
  const value = useContext(context);
  if (value === null) throw new Error(`${name} is missing`);
  return value;
}
