import { describe, expect, it } from "vitest";

import { withRefreshOutcome, type WriteCommandResult } from "@/domain/mutations/WriteCommandResult";

describe("withRefreshOutcome", () => {
  it("promotes a saved write when the canonical refresh fails", () => {
    const result: WriteCommandResult<number> = { outcome: "saved", value: 7, causalityRevision: 2 };
    expect(withRefreshOutcome(result, false)).toEqual({ outcome: "saved-refresh-required", value: 7, causalityRevision: 2 });
  });

  it("preserves failed write outcomes", () => {
    const result: WriteCommandResult<number> = { outcome: "stale", diagnosticId: "diag-1" };
    expect(withRefreshOutcome(result, false)).toBe(result);
  });
});
