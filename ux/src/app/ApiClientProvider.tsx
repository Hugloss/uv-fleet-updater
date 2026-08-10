import { createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useState, useSyncExternalStore } from "react";

import { createApiClient } from "@/app/createApiClient";
import type { ApiClient } from "@/domain/api/ApiClient";
import { CausalityClock } from "@/domain/concurrency/CausalityClock";
import { MutationController, type MutationScope } from "@/domain/concurrency/MutationController";
import { ReadController } from "@/domain/concurrency/ReadController";
import type { WriteCommandResult } from "@/domain/mutations/WriteCommandResult";
import { readScopesInvalidatedByMutation } from "@/domain/reads/readInvalidation";

interface ApiContextValue {
  client: ApiClient;
  mutations: MutationController;
  reads: ReadController;
  mutationFeedback: WriteCommandResult<unknown> | null;
  reportMutationResult: (scope: MutationScope, result: WriteCommandResult<unknown>) => void;
  clearMutationFeedback: () => void;
}

interface ApiClientProviderProps {
  children: ReactNode;
  client?: ApiClient;
  mutationController?: MutationController;
  readController?: ReadController;
}

const ApiContext = createContext<ApiContextValue | null>(null);

export function ApiClientProvider({ children, client: suppliedClient, mutationController, readController }: ApiClientProviderProps) {
  const [mutationFeedback, setMutationFeedback] = useState<WriteCommandResult<unknown> | null>(null);
  const transport = useMemo(() => {
    const causality = mutationController?.causality ?? readController?.causality ?? new CausalityClock();
    if (mutationController !== undefined && readController !== undefined && mutationController.causality !== readController.causality) {
      throw new Error("ApiClientProvider requires read and mutation controllers to share one causality clock");
    }
    const mutations = mutationController ?? new MutationController(causality);
    const reads = readController ?? new ReadController(causality);
    return { client: suppliedClient ?? createApiClient(mutations), mutations, reads };
  }, [mutationController, readController, suppliedClient]);
  const reportMutationResult = useCallback((scope: MutationScope, result: WriteCommandResult<unknown>) => {
    if (result.outcome === "saved" || result.outcome === "saved-refresh-required") {
      transport.mutations.causality.observe(result.causalityRevision);
      transport.reads.causality.observe(result.causalityRevision);
      transport.reads.invalidateMany(readScopesInvalidatedByMutation(scope), result.causalityRevision);
    }
    if (result.outcome !== "superseded") setMutationFeedback(result);
  }, [transport.reads]);
  const clearMutationFeedback = useCallback(() => setMutationFeedback(null), []);
  const value = useMemo<ApiContextValue>(() => ({
    ...transport,
    mutationFeedback,
    reportMutationResult,
    clearMutationFeedback,
  }), [clearMutationFeedback, mutationFeedback, reportMutationResult, transport]);
  return <ApiContext.Provider value={value}>{children}</ApiContext.Provider>;
}

export function useApiClient(): ApiClient {
  return useApiContext().client;
}

export function useReadController(): ReadController {
  return useApiContext().reads;
}

export function useMutationBusy(): boolean {
  const mutations = useApiContext().mutations;
  return useSyncExternalStore(mutations.subscribe, mutations.getSnapshot, mutations.getSnapshot);
}

export function useMutationIdentity(scope: MutationScope, identity: string | null): void {
  const mutations = useApiContext().mutations;
  useEffect(() => {
    mutations.setIdentity(scope, identity);
  }, [identity, mutations, scope]);
}

export function useSetMutationIdentity(scope: MutationScope): (identity: string | null) => void {
  const mutations = useApiContext().mutations;
  return useCallback((identity: string | null) => mutations.setIdentity(scope, identity), [mutations, scope]);
}

export function useReportMutationResult(scope: MutationScope): (result: WriteCommandResult<unknown>) => void {
  const report = useApiContext().reportMutationResult;
  return useCallback((result: WriteCommandResult<unknown>) => report(scope, result), [report, scope]);
}

export interface MutationFeedbackState {
  result: WriteCommandResult<unknown> | null;
  clear(): void;
}

export function useMutationFeedbackState(): MutationFeedbackState {
  const context = useApiContext();
  return { result: context.mutationFeedback, clear: context.clearMutationFeedback };
}

function useApiContext(): ApiContextValue {
  const value = useContext(ApiContext);
  if (value === null) throw new Error("ApiClientProvider is missing");
  return value;
}
