import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { api } from "@/api/client";
import { FleetRunEventType, FleetRunStatus, PythonCampaignMode, WorkflowExecutionStatus } from "@/api/generated/enums";
import type {
  AdoptUvPreview,
  DependencyCampaignPreview,
  DependencyGroupCampaignPreview,
  PythonCampaignPreview,
  WorkflowCatalog,
  WorkflowCreate,
  FleetCommandCenter,
  FleetSecuritySummary,
  OperationTarget,
  FleetRunDetail,
  FleetRunEventBatch,
  FleetRunHistoryItem,
  FleetRunState,
  FleetSnapshot,
  OperationAction,
  PrivacyStatus,
  SystemHealth,
} from "@/api/models";

const RUN_POLL_MS = 400;

export function useOverviewData() {
  const { t } = useTranslation();
  const [health, setHealth] = useState<SystemHealth | null>(null);
  const [privacy, setPrivacy] = useState<PrivacyStatus | null>(null);
  const [locations, setLocations] = useState<string[]>([]);
  const [fleet, setFleet] = useState<FleetSnapshot | null>(null);
  const [loading, setLoading] = useState(true);
  const [activeRun, setActiveRun] = useState<FleetRunState | null>(null);
  const [runHistory, setRunHistory] = useState<FleetRunHistoryItem[]>([]);
  const [historyCursor, setHistoryCursor] = useState<number | null>(null);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [selectedRun, setSelectedRun] = useState<FleetRunDetail | null>(null);
  const [recentRunDetail, setRecentRunDetail] = useState<FleetRunDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [campaign, setCampaign] = useState<DependencyCampaignPreview | null>(null);
  const [campaignLoading, setCampaignLoading] = useState(false);
  const [pythonCampaign, setPythonCampaign] = useState<PythonCampaignPreview | null>(null);
  const [pythonCampaignLoading, setPythonCampaignLoading] = useState(false);
  const [groupCampaign, setGroupCampaign] = useState<DependencyGroupCampaignPreview | null>(null);
  const [groupCampaignLoading, setGroupCampaignLoading] = useState(false);
  const [workflows, setWorkflows] = useState<WorkflowCatalog | null>(null);
  const [commandCenter, setCommandCenter] = useState<FleetCommandCenter | null>(null);
  const [security, setSecurity] = useState<FleetSecuritySummary | null>(null);
  const [adoptUv, setAdoptUv] = useState<AdoptUvPreview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const watchedRun = useRef<string | null>(null);

  const refreshFleet = useCallback(async () => {
    const snapshot = await api.fleet();
    setFleet(snapshot);
    setActiveRun(snapshot.active_fleet_run?.run ?? null);
    return snapshot;
  }, []);

  const refreshHistory = useCallback(async () => {
    setHistoryLoading(true);
    try {
      const page = await api.fleetRunHistory();
      setRunHistory(page.items);
      setHistoryCursor(page.next_before_revision ?? null);
      return page;
    } catch {
      setError(t("errors.history"));
      return null;
    } finally {
      setHistoryLoading(false);
    }
  }, [t]);

  const loadMoreHistory = useCallback(async () => {
    if (historyCursor === null || historyLoading) return;
    setHistoryLoading(true);
    try {
      const page = await api.fleetRunHistory(historyCursor);
      setRunHistory((current) => [...current, ...page.items]);
      setHistoryCursor(page.next_before_revision ?? null);
    } catch {
      setError(t("errors.history"));
    } finally {
      setHistoryLoading(false);
    }
  }, [historyCursor, historyLoading, t]);

  const selectRun = useCallback(async (runId: string) => {
    setDetailLoading(true);
    setError(null);
    try {
      setSelectedRun(await api.fleetRunDetail(runId));
    } catch {
      setError(t("errors.runDetail"));
    } finally {
      setDetailLoading(false);
    }
  }, [t]);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [healthResult, privacyResult, locationResult, fleetResult] = await Promise.all([
        api.health(),
        api.privacy(),
        api.locations(),
        api.fleet(),
      ]);
      setHealth(healthResult);
      setPrivacy(privacyResult);
      setLocations(locationResult.locations);
      setFleet(fleetResult);
      setActiveRun(fleetResult.active_fleet_run?.run ?? null);
      if (fleetResult.active_fleet_run) setRecentRunDetail(fleetResult.active_fleet_run);
    } catch {
      setError(t("errors.refresh"));
    } finally {
      setLoading(false);
    }
  }, [t]);

  const refreshProductViews = useCallback(async () => {
    const [commandsResult, securityResult, adoptResult, workflowResult] = await Promise.all([
      api.fleetCommands(),
      api.fleetSecurity(),
      api.adoptUvPreview(),
      api.workflows(),
    ]);
    setCommandCenter(commandsResult);
    setSecurity(securityResult);
    setAdoptUv(adoptResult);
    setWorkflows(workflowResult);
  }, []);

  const locationsChanged = useCallback(
    async (next: string[]) => {
      setLocations(next);
      try {
        await refreshFleet();
        setError(null);
      } catch {
        setError(t("errors.discovery"));
      }
    },
    [refreshFleet, t],
  );

  const setExcluded = useCallback(
    async (repository: string, excluded: boolean) => {
      setError(null);
      try {
        if (excluded) await api.excludeRepository(repository);
        else await api.includeRepository(repository);
        await refreshFleet();
      } catch {
        setError(t(excluded ? "errors.exclude" : "errors.include"));
      }
    },
    [refreshFleet, t],
  );

  const previewCampaign = useCallback(async (packageName: string) => {
    setCampaignLoading(true);
    setError(null);
    try {
      setCampaign(await api.dependencyCampaign(packageName));
    } catch {
      setError(t("errors.campaign"));
    } finally {
      setCampaignLoading(false);
    }
  }, [t]);

  const previewPythonCampaign = useCallback(async (version: string, minimumSupported: boolean) => {
    setPythonCampaignLoading(true);
    setError(null);
    try { setPythonCampaign(await api.pythonCampaign(version, minimumSupported)); }
    catch { setError(t("errors.pythonCampaign")); }
    finally { setPythonCampaignLoading(false); }
  }, [t]);

  const previewGroupCampaign = useCallback(async (group: string) => {
    setGroupCampaignLoading(true);
    setError(null);
    try { setGroupCampaign(await api.dependencyGroupCampaign(group)); }
    catch { setError(t("errors.groupCampaign")); }
    finally { setGroupCampaignLoading(false); }
  }, [t]);

  const createWorkflow = useCallback(async (workflow: WorkflowCreate) => {
    try { await api.createWorkflow(workflow); setWorkflows(await api.workflows()); }
    catch { setError(t("errors.workflow")); }
  }, [t]);

  const updateWorkflow = useCallback(async (workflowId: string, workflow: WorkflowCreate) => {
    try { await api.updateWorkflow(workflowId, workflow); setWorkflows(await api.workflows()); }
    catch { setError(t("errors.workflow")); }
  }, [t]);

  const deleteWorkflow = useCallback(async (workflowId: string) => {
    try { await api.deleteWorkflow(workflowId); setWorkflows(await api.workflows()); }
    catch { setError(t("errors.workflow")); }
  }, [t]);

  const runWorkflow = useCallback(async (workflowId: string) => {
    try { await api.startWorkflow(workflowId); setWorkflows(await api.workflows()); await refreshFleet(); }
    catch { setError(t("errors.workflow")); }
  }, [refreshFleet, t]);

  const cancelFleet = useCallback(async () => {
    const runId = activeRun?.fleet_run_id;
    if (!runId) return;
    setError(null);
    try {
      setActiveRun(await api.cancelFleetRun(runId));
    } catch {
      setError(t("errors.cancelOperation"));
    }
  }, [activeRun?.fleet_run_id, t]);

  const runFleet = useCallback(
    async (
      action: OperationAction,
      options?: { target?: OperationTarget | null; repositoryIds?: string[] },
    ) => {
      setError(null);
      try {
        const run = await api.startFleetRun(action, options);
        setActiveRun(run);
        setRecentRunDetail(null);
        await refreshHistory();
        void api.fleetRunDetail(run.fleet_run_id).then(setRecentRunDetail).catch(() => undefined);
      } catch {
        setError(t("errors.operation"));
      }
    },
    [refreshHistory, t],
  );

  const applyRunBatch = useCallback(
    async (batch: FleetRunEventBatch) => {
      setActiveRun(batch.run);
      const repositoryCompleted = batch.events.some(
        (event) => event.event_type === FleetRunEventType.REPOSITORY_COMPLETED,
      );
      const terminal =
        batch.run.status === FleetRunStatus.COMPLETED ||
        batch.run.status === FleetRunStatus.CANCELLED ||
        batch.run.status === FleetRunStatus.FAILED;
      if (repositoryCompleted || terminal) {
        void api.fleetRunDetail(batch.run.fleet_run_id).then(setRecentRunDetail).catch(() => undefined);
        await Promise.all([
          refreshFleet(),
          refreshHistory(),
          campaign ? previewCampaign(campaign.target.package) : Promise.resolve(),
          pythonCampaign ? previewPythonCampaign(pythonCampaign.target.version, pythonCampaign.target.mode === PythonCampaignMode.MINIMUM_SUPPORTED) : Promise.resolve(),
          groupCampaign ? previewGroupCampaign(groupCampaign.target.group) : Promise.resolve(),
        ]);
        if (terminal) void refreshProductViews().catch(() => undefined);
        if (selectedRun?.run.fleet_run_id === batch.run.fleet_run_id) {
          await selectRun(batch.run.fleet_run_id);
        }
      }
      if (terminal) setActiveRun(null);
    },
    [campaign, groupCampaign, previewCampaign, previewGroupCampaign, previewPythonCampaign, pythonCampaign, refreshFleet, refreshHistory, refreshProductViews, selectRun, selectedRun?.run.fleet_run_id],
  );

  useEffect(() => {
    const runId = activeRun?.fleet_run_id;
    if (!runId || watchedRun.current === runId) return;
    watchedRun.current = runId;
    let cancelled = false;
    let sequence = 0;
    let failures = 0;
    let timer: number | undefined;

    const poll = async () => {
      try {
        const batch = await api.fleetRunEvents(runId, sequence);
        sequence = batch.next_sequence;
        failures = 0;
        setError(null);
        if (cancelled) return;
        await applyRunBatch(batch);
        if (
          batch.run.status !== FleetRunStatus.COMPLETED &&
          batch.run.status !== FleetRunStatus.CANCELLED &&
          batch.run.status !== FleetRunStatus.FAILED
        ) {
          timer = window.setTimeout(() => void poll(), RUN_POLL_MS);
        } else {
          watchedRun.current = null;
        }
      } catch {
        if (!cancelled) {
          failures += 1;
          setError(t("errors.operationProgress"));
          const delay = Math.min(5_000, RUN_POLL_MS * 2 ** Math.min(failures, 4));
          timer = window.setTimeout(() => void poll(), delay);
        }
      }
    };

    void poll();
    return () => {
      cancelled = true;
      if (timer !== undefined) window.clearTimeout(timer);
      if (watchedRun.current === runId) watchedRun.current = null;
    };
  }, [activeRun?.fleet_run_id, applyRunBatch, t]);

  useEffect(() => {
    const timer = window.setInterval(() => {
      void api.workflows().then((next) => {
        setWorkflows(next);
        const running = (next.workflows ?? []).some((item) => item.latest_execution?.status === WorkflowExecutionStatus.RUNNING || item.latest_execution?.status === WorkflowExecutionStatus.QUEUED);
        if (running && activeRun === null) void refreshFleet();
      }).catch(() => undefined);
    }, 3000);
    return () => window.clearInterval(timer);
  }, [activeRun, refreshFleet]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  return {
    health,
    privacy,
    locations,
    fleet,
    loading,
    activeRun,
    runHistory,
    historyLoading,
    hasMoreHistory: historyCursor !== null,
    selectedRun,
    recentRunDetail,
    detailLoading,
    campaign,
    campaignLoading,
    pythonCampaign,
    pythonCampaignLoading,
    groupCampaign,
    groupCampaignLoading,
    workflows,
    commandCenter,
    security,
    adoptUv,
    error,
    refresh,
    refreshHistory,
    refreshProductViews,
    locationsChanged,
    setExcluded,
    previewCampaign,
    previewPythonCampaign,
    previewGroupCampaign,
    createWorkflow,
    updateWorkflow,
    deleteWorkflow,
    runWorkflow,
    runFleet,
    cancelFleet,
    loadMoreHistory,
    selectRun,
  };
}

export type OverviewData = ReturnType<typeof useOverviewData>;
