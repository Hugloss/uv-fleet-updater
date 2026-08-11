import { recordReadFailure } from "@/app/reads/recordReadFailure";
import { FleetRunEventType } from "@/domain/api/generated/enums";
import type { ApiClient } from "@/domain/api/ApiClient";
import type { FleetRunDetail, FleetRunState } from "@/domain/api/models";
import type { ReadController } from "@/domain/concurrency/ReadController";
import { isFleetRunTerminal, runPollDelay } from "@/domain/fleet/runLifecycle";

const RUN_POLL_MS = 400;

export interface FleetRunWatchCallbacks {
  onBatch(run: FleetRunState): void;
  onProgress(): void;
  onDetail(detail: FleetRunDetail): void;
  onError(): void;
  onHealthy(): void;
  onTerminal(): void;
}

export function watchFleetRun(
  client: ApiClient,
  reads: ReadController,
  runId: string,
  errorMessage: string,
  callbacks: FleetRunWatchCallbacks,
): () => void {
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
      const repositoryCompleted = batch.events.some(
        (event) => event.event_type === FleetRunEventType.REPOSITORY_COMPLETED,
      );
      const terminal = isFleetRunTerminal(batch.run);
      if (repositoryCompleted || terminal) {
        callbacks.onProgress();
        void loadFleetRunDetail(client, reads, runId, errorMessage, callbacks.onDetail);
      }
      if (terminal) callbacks.onTerminal();
      else timer = window.setTimeout(() => void poll(), RUN_POLL_MS);
    } catch (error) {
      if (stopped) return;
      recordReadFailure(`GET /fleet/runs/${runId}/events`, error, errorMessage);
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

export async function loadFleetRunDetail(
  client: ApiClient,
  reads: ReadController,
  runId: string,
  errorMessage: string,
  accept: (detail: FleetRunDetail) => void,
): Promise<void> {
  try {
    const execution = await reads.execute(
      "fleet-run-detail",
      runId,
      (signal) => client.fleetRunDetail(runId, { signal }),
    );
    if (execution.outcome === "accepted") accept(execution.value);
  } catch (error) {
    recordReadFailure(`GET /fleet/runs/${runId}`, error, errorMessage);
  }
}
