import type { TFunction } from "i18next";

import {
  FleetRunOutcome as FleetRunOutcomeValue,
  FleetRunStatus as FleetRunStatusValue,
  OperationAction as OperationActionValue,
  OperationTargetKind,
  UvRecipeId as UvRecipeIdValue,
  Verdict as VerdictValue,
} from "@/api/generated/enums";
import type {
  FleetRunOutcome,
  FleetRunStatus,
  OperationAction,
  OperationTarget,
  Verdict,
} from "@/api/models";

export type BadgeTone = "success" | "info" | "warning" | "danger" | "neutral";

export function actionLabel(t: TFunction, action: OperationAction): string {
  switch (action) {
    case OperationActionValue.INIT: return t("operations.action.init");
    case OperationActionValue.PLAN: return t("operations.action.plan");
    case OperationActionValue.UPDATE: return t("operations.action.update");
    case OperationActionValue.STATUS: return t("operations.action.status");
    case OperationActionValue.VERIFY: return t("operations.action.verify");
    case OperationActionValue.GIT_READY: return t("operations.action.gitReady");
    case OperationActionValue.GIT_PREPARE: return t("operations.action.gitPrepare");
    case OperationActionValue.PREPARE_REVIEW: return t("operations.action.prepareReview");
    case OperationActionValue.RECIPE: return t("operations.action.recipe");
    case OperationActionValue.ADOPT_UV: return t("operations.action.adoptUv");
  }
}

export function targetLabel(target: OperationTarget | null | undefined): string | null {
  if (!target) return null;
  if ("package" in target) return target.package;
  if (target.kind === OperationTargetKind.RECIPE) return target.recipe === UvRecipeIdValue.RUN_TASK && target.task ? `${target.recipe}: ${target.task}` : target.recipe;
  return "Adopt UV";
}

export function outcomeTone(outcome: FleetRunOutcome): BadgeTone {
  switch (outcome) {
    case FleetRunOutcomeValue.SUCCESS: return "success";
    case FleetRunOutcomeValue.ATTENTION_REQUIRED: return "warning";
    case FleetRunOutcomeValue.CANCELLED: return "warning";
    case FleetRunOutcomeValue.FAILED: return "danger";
    case FleetRunOutcomeValue.IN_PROGRESS: return "info";
  }
}

export function outcomeLabel(t: TFunction, outcome: FleetRunOutcome): string {
  switch (outcome) {
    case FleetRunOutcomeValue.SUCCESS: return t("operations.outcome.SUCCESS");
    case FleetRunOutcomeValue.ATTENTION_REQUIRED: return t("operations.outcome.ATTENTION_REQUIRED");
    case FleetRunOutcomeValue.CANCELLED: return t("operations.outcome.CANCELLED");
    case FleetRunOutcomeValue.FAILED: return t("operations.outcome.FAILED");
    case FleetRunOutcomeValue.IN_PROGRESS: return t("operations.outcome.IN_PROGRESS");
  }
}

export function runStatusLabel(t: TFunction, status: FleetRunStatus): string {
  switch (status) {
    case FleetRunStatusValue.QUEUED: return t("history.status.QUEUED");
    case FleetRunStatusValue.RUNNING: return t("history.status.RUNNING");
    case FleetRunStatusValue.CANCELLING: return t("history.status.CANCELLING");
    case FleetRunStatusValue.COMPLETED: return t("history.status.COMPLETED");
    case FleetRunStatusValue.CANCELLED: return t("history.status.CANCELLED");
    case FleetRunStatusValue.FAILED: return t("history.status.FAILED");
  }
}

export function runStatusTone(status: FleetRunStatus): BadgeTone {
  switch (status) {
    case FleetRunStatusValue.COMPLETED: return "success";
    case FleetRunStatusValue.FAILED: return "danger";
    case FleetRunStatusValue.CANCELLED: return "warning";
    case FleetRunStatusValue.CANCELLING: return "warning";
    case FleetRunStatusValue.RUNNING: return "info";
    case FleetRunStatusValue.QUEUED: return "neutral";
  }
}

export function verdictTone(verdict: Verdict): BadgeTone {
  if (verdict === VerdictValue.READY) return "success";
  if (verdict === VerdictValue.UPDATED) return "info";
  if (verdict === VerdictValue.FAILED) return "danger";
  if (verdict === VerdictValue.MANUAL_ACTION_REQUIRED) return "warning";
  return "neutral";
}

export function verdictLabel(t: TFunction, verdict: Verdict): string {
  switch (verdict) {
    case VerdictValue.UNKNOWN: return t("repositories.verdict.UNKNOWN");
    case VerdictValue.NOT_CHECKED: return t("repositories.verdict.NOT_CHECKED");
    case VerdictValue.READY: return t("repositories.verdict.READY");
    case VerdictValue.UPDATED: return t("repositories.verdict.UPDATED");
    case VerdictValue.UNCHANGED: return t("repositories.verdict.UNCHANGED");
    case VerdictValue.FAILED: return t("repositories.verdict.FAILED");
    case VerdictValue.MANUAL_ACTION_REQUIRED: return t("repositories.verdict.MANUAL_ACTION_REQUIRED");
    case VerdictValue.EXCLUDED: return t("repositories.verdict.EXCLUDED");
  }
}

export function requiresReadyInit(action: OperationAction): boolean {
  return action === OperationActionValue.PLAN || action === OperationActionValue.UPDATE;
}
