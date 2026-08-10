import { FleetRunStatus } from "@/domain/api/generated/enums";
import type { FleetRunState } from "@/domain/api/models";

export function isFleetRunTerminal(run: FleetRunState): boolean {
  return run.status === FleetRunStatus.COMPLETED
    || run.status === FleetRunStatus.CANCELLED
    || run.status === FleetRunStatus.FAILED;
}

export function runPollDelay(failures: number, baseMilliseconds = 400): number {
  return Math.min(5_000, baseMilliseconds * 2 ** Math.min(failures, 4));
}
