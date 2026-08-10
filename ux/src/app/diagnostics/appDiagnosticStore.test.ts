import { describe, expect, it } from "vitest";

import { appDiagnosticStore } from "@/app/diagnostics/appDiagnosticStore";
import { ApiError } from "@/domain/api/ApiError";

describe("appDiagnosticStore", () => {
  it("redacts sensitive values and deduplicates repeated handled errors", () => {
    appDiagnosticStore.clear();
    const error = new ApiError(
      "Failed at C:\\Users\\alice\\repo with ?token=secret-value",
      503,
      "SERVICE_UNAVAILABLE",
      true,
    );
    const first = appDiagnosticStore.record({ source: "GET /fleet", error });
    const second = appDiagnosticStore.record({ source: "GET /fleet", error });

    expect(second.id).toBe(first.id);
    expect(second.occurrences).toBe(2);
    expect(second.message).not.toContain("alice");
    expect(second.message).not.toContain("secret-value");
    expect(appDiagnosticStore.getSnapshot()).toHaveLength(1);
  });
});
