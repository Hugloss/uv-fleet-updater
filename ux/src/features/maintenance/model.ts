import { FleetScope, ReadinessState, ResultFreshness, Verdict } from "@/domain/api/generated/enums";
import type { FleetRepository, FleetRunState, ReviewPreparation } from "@/domain/api/models";

export type MaintenanceStage = "add-repositories" | "running" | "resolve" | "check" | "preview" | "apply" | "review";

export interface MaintenanceState {
  stage: MaintenanceStage;
  selected: FleetRepository[];
  ready: number;
  needsAttention: number;
  currentPlans: number;
  currentUpdates: number;
  reviewableIds: string[];
}

function currentPlanVerdict(repository: FleetRepository): string | null {
  return repository.plan?.freshness === ResultFreshness.CURRENT ? repository.plan.report.repository_verdict ?? null : null;
}

function currentUpdateVerdict(repository: FleetRepository): string | null {
  return repository.update?.freshness === ResultFreshness.CURRENT ? repository.update.report.repository_verdict ?? null : null;
}

export function maintenanceState(
  repositories: FleetRepository[],
  selectedIds: string[],
  activeRun: FleetRunState | null,
  reviewPreparation: ReviewPreparation | null,
): MaintenanceState {
  const selectedSet = new Set(selectedIds);
  const included = repositories.filter((item) => item.scope === FleetScope.INCLUDED);
  const selected = included.filter((item) => selectedSet.has(item.repository.repository_id));
  const ready = selected.filter((item) => item.readiness_state === ReadinessState.READY).length;
  const needsAttention = selected.filter((item) => {
    if (item.readiness_state === ReadinessState.FAILED || item.readiness_state === ReadinessState.MANUAL_ACTION_REQUIRED) return true;
    return [item.plan, item.update, item.verify].some((state) =>
      state?.freshness === ResultFreshness.CURRENT &&
      (state.report.repository_verdict === Verdict.FAILED || state.report.repository_verdict === Verdict.MANUAL_ACTION_REQUIRED),
    );
  }).length;
  const currentPlans = selected.filter((item) => {
    const verdict = currentPlanVerdict(item);
    return verdict === Verdict.UNCHANGED || verdict === Verdict.UPDATED || verdict === Verdict.READY;
  }).length;
  const currentUpdates = selected.filter((item) => {
    const verdict = currentUpdateVerdict(item);
    return verdict === Verdict.UNCHANGED || verdict === Verdict.UPDATED;
  }).length;
  const reviewableSet = new Set((reviewPreparation?.repositories ?? []).map((item) => item.repository_id));
  const reviewableIds = selected.filter((item) => reviewableSet.has(item.repository.repository_id)).map((item) => item.repository.repository_id);

  let stage: MaintenanceStage;
  if (included.length === 0) stage = "add-repositories";
  else if (activeRun !== null) stage = "running";
  else if (needsAttention > 0) stage = "resolve";
  else if (reviewableIds.length > 0) stage = "review";
  else if (selected.length === 0 || ready < selected.length) stage = "check";
  else if (currentPlans < selected.length) stage = "preview";
  else stage = "apply";

  return { stage, selected, ready, needsAttention, currentPlans, currentUpdates, reviewableIds };
}
