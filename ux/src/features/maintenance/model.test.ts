import { describe, expect, it } from "vitest";

import { FleetScope, ReadinessState, ResultFreshness, Verdict } from "@/api/generated/enums";
import type { FleetRepository, ReviewPreparation } from "@/api/models";
import { maintenanceState } from "@/features/maintenance/model";

function repo(overrides: Partial<FleetRepository> = {}): FleetRepository {
  return {
    repository: { repository_id: "repo-1", name: "repo", path: "/repo" },
    scope: FleetScope.INCLUDED,
    readiness_state: ReadinessState.READY,
    guidance: { reason_code: "READY", phase: "NONE", risk: "NONE", can_auto_fix: false, auto_fix_action: "NONE", evidence: [], system_actions: [] },
    ...overrides,
  } as FleetRepository;
}

describe("maintenanceState", () => {
  it("starts with repository setup when there is no included fleet", () => {
    expect(maintenanceState([], [], null, null).stage).toBe("add-repositories");
  });

  it("previews after the selected repository is ready", () => {
    const repository = repo();
    expect(maintenanceState([repository], [repository.repository.repository_id], null, null).stage).toBe("preview");
  });

  it("applies after a current successful preview", () => {
    const repository = repo({
      plan: { freshness: ResultFreshness.CURRENT, report: { repository_verdict: Verdict.UNCHANGED } } as any,
    });
    expect(maintenanceState([repository], [repository.repository.repository_id], null, null).stage).toBe("apply");
  });

  it("prioritizes review preparation after update invalidates readiness", () => {
    const repository = repo({ readiness_state: ReadinessState.STALE });
    const review = { repositories: [repository.repository], update_fleet_run_id: "run-1", target: null } as ReviewPreparation;
    expect(maintenanceState([repository], [repository.repository.repository_id], null, review).stage).toBe("review");
  });

  it("directs failed repositories to issue resolution", () => {
    const repository = repo({ readiness_state: ReadinessState.FAILED });
    expect(maintenanceState([repository], [repository.repository.repository_id], null, null).stage).toBe("resolve");
  });

  it("resolves real failures before preparing successful siblings for review", () => {
    const failed = repo({ repository: { repository_id: "repo-failed", name: "failed", path: "/failed" }, readiness_state: ReadinessState.FAILED });
    const updated = repo({ repository: { repository_id: "repo-updated", name: "updated", path: "/updated" }, readiness_state: ReadinessState.STALE });
    const review = { repositories: [updated.repository], update_fleet_run_id: "run-1", target: null } as ReviewPreparation;
    expect(maintenanceState([failed, updated], ["repo-failed", "repo-updated"], null, review).stage).toBe("resolve");
  });
});
