import { describe, expect, it } from "vitest";

import { FleetScope, OperationAction, OperationPhase, ReadinessState, ReasonCode, ResultFreshness, RiskLevel, Verdict } from "@/domain/api/generated/enums";
import type { FleetRepository, ReviewPreparation } from "@/domain/api/models";
import { maintenanceState } from "@/features/maintenance/model";

function repo(overrides: Partial<FleetRepository> = {}): FleetRepository {
  return {
    repository: { repository_id: "repo-1", name: "repo", path: "/repo" },
    scope: FleetScope.INCLUDED,
    readiness_state: ReadinessState.READY,
    guidance: {
      reason_code: ReasonCode.READY,
      phase: OperationPhase.READY,
      risk: RiskLevel.NONE,
      can_auto_fix: false,
      auto_fix_action: null,
      evidence: {},
      system_actions: [],
    },
    ...overrides,
  };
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
    const identity = { repository_id: "repo-1", name: "repo", path: "/repo" };
    const explanation = { reason_code: ReasonCode.READY, phase: OperationPhase.READY };
    const repository = repo({
      repository: identity,
      plan: {
        freshness: ResultFreshness.CURRENT,
        explanation,
        report: {
          provenance: {
            operation_id: "op-1",
            repository_id: identity.repository_id,
            started_at: "2026-08-10T10:00:00Z",
            finished_at: "2026-08-10T10:00:01Z",
          },
          action: OperationAction.PLAN,
          repository: identity,
          reason_code: ReasonCode.READY,
          repository_verdict: Verdict.UNCHANGED,
        },
      },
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
