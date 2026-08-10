import type { CausalityRevision } from "@/domain/concurrency/CausalityClock";

export type WriteCommandOutcome = "saved" | "saved-refresh-required" | "stale" | "write-error" | "superseded";

export type WriteCommandResult<Value> =
  | { readonly outcome: "saved"; readonly value: Value; readonly causalityRevision: CausalityRevision }
  | { readonly outcome: "saved-refresh-required"; readonly value: Value; readonly causalityRevision: CausalityRevision }
  | { readonly outcome: "stale"; readonly diagnosticId: string }
  | { readonly outcome: "write-error"; readonly diagnosticId: string; readonly recoverable: boolean }
  | { readonly outcome: "superseded"; readonly scope: string };

export function withRefreshOutcome<Value>(
  result: WriteCommandResult<Value>,
  refreshed: boolean,
): WriteCommandResult<Value> {
  if (result.outcome !== "saved" || refreshed) return result;
  return {
    outcome: "saved-refresh-required",
    value: result.value,
    causalityRevision: result.causalityRevision,
  };
}
