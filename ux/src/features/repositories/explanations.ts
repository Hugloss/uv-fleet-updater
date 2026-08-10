import type { TFunction } from "i18next";

import { ReasonCode as ReasonCodeValue } from "@/api/generated/enums";
import type { ReasonCode } from "@/api/models";

export interface ExplanationCopy {
  what: string;
  reason: string;
  impact: string;
  nextAction: string;
}

export function explanationCopy(t: TFunction, code: ReasonCode): ExplanationCopy {
  switch (code) {
    case ReasonCodeValue.EXCLUDED:
      return {
        what: t("explanations.EXCLUDED.what"),
        reason: t("explanations.EXCLUDED.reason"),
        impact: t("explanations.EXCLUDED.impact"),
        nextAction: t("explanations.EXCLUDED.nextAction"),
      };
    case ReasonCodeValue.NOT_CHECKED:
      return {
        what: t("explanations.NOT_CHECKED.what"),
        reason: t("explanations.NOT_CHECKED.reason"),
        impact: t("explanations.NOT_CHECKED.impact"),
        nextAction: t("explanations.NOT_CHECKED.nextAction"),
      };
    case ReasonCodeValue.READY:
      return {
        what: t("explanations.READY.what"),
        reason: t("explanations.READY.reason"),
        impact: t("explanations.READY.impact"),
        nextAction: t("explanations.READY.nextAction"),
      };
    case ReasonCodeValue.READINESS_STALE:
      return {
        what: t("explanations.READINESS_STALE.what"),
        reason: t("explanations.READINESS_STALE.reason"),
        impact: t("explanations.READINESS_STALE.impact"),
        nextAction: t("explanations.READINESS_STALE.nextAction"),
      };
    case ReasonCodeValue.DIRTY_WORKTREE:
      return {
        what: t("explanations.DIRTY_WORKTREE.what"),
        reason: t("explanations.DIRTY_WORKTREE.reason"),
        impact: t("explanations.DIRTY_WORKTREE.impact"),
        nextAction: t("explanations.DIRTY_WORKTREE.nextAction"),
      };
    case ReasonCodeValue.UV_LOCK_MISSING:
      return {
        what: t("explanations.UV_LOCK_MISSING.what"),
        reason: t("explanations.UV_LOCK_MISSING.reason"),
        impact: t("explanations.UV_LOCK_MISSING.impact"),
        nextAction: t("explanations.UV_LOCK_MISSING.nextAction"),
      };
    case ReasonCodeValue.TOOLING_REQUIRED:
      return {
        what: t("explanations.TOOLING_REQUIRED.what"),
        reason: t("explanations.TOOLING_REQUIRED.reason"),
        impact: t("explanations.TOOLING_REQUIRED.impact"),
        nextAction: t("explanations.TOOLING_REQUIRED.nextAction"),
      };
    case ReasonCodeValue.REMOTE_AHEAD:
      return {
        what: t("explanations.REMOTE_AHEAD.what"),
        reason: t("explanations.REMOTE_AHEAD.reason"),
        impact: t("explanations.REMOTE_AHEAD.impact"),
        nextAction: t("explanations.REMOTE_AHEAD.nextAction"),
      };
    case ReasonCodeValue.REMOTE_DIVERGED:
      return {
        what: t("explanations.REMOTE_DIVERGED.what"),
        reason: t("explanations.REMOTE_DIVERGED.reason"),
        impact: t("explanations.REMOTE_DIVERGED.impact"),
        nextAction: t("explanations.REMOTE_DIVERGED.nextAction"),
      };
    case ReasonCodeValue.REMOTE_UNAVAILABLE:
      return {
        what: t("explanations.REMOTE_UNAVAILABLE.what"),
        reason: t("explanations.REMOTE_UNAVAILABLE.reason"),
        impact: t("explanations.REMOTE_UNAVAILABLE.impact"),
        nextAction: t("explanations.REMOTE_UNAVAILABLE.nextAction"),
      };
    case ReasonCodeValue.DEPENDENCIES_UPDATED:
      return {
        what: t("explanations.DEPENDENCIES_UPDATED.what"),
        reason: t("explanations.DEPENDENCIES_UPDATED.reason"),
        impact: t("explanations.DEPENDENCIES_UPDATED.impact"),
        nextAction: t("explanations.DEPENDENCIES_UPDATED.nextAction"),
      };
    case ReasonCodeValue.NO_UPDATES:
      return {
        what: t("explanations.NO_UPDATES.what"),
        reason: t("explanations.NO_UPDATES.reason"),
        impact: t("explanations.NO_UPDATES.impact"),
        nextAction: t("explanations.NO_UPDATES.nextAction"),
      };
    case ReasonCodeValue.TESTS_FAILED:
      return {
        what: t("explanations.TESTS_FAILED.what"),
        reason: t("explanations.TESTS_FAILED.reason"),
        impact: t("explanations.TESTS_FAILED.impact"),
        nextAction: t("explanations.TESTS_FAILED.nextAction"),
      };
    case ReasonCodeValue.VULNERABILITIES_FOUND:
      return {
        what: t("explanations.VULNERABILITIES_FOUND.what"),
        reason: t("explanations.VULNERABILITIES_FOUND.reason"),
        impact: t("explanations.VULNERABILITIES_FOUND.impact"),
        nextAction: t("explanations.VULNERABILITIES_FOUND.nextAction"),
      };
    case ReasonCodeValue.AUDIT_UNAVAILABLE:
      return {
        what: t("explanations.AUDIT_UNAVAILABLE.what"),
        reason: t("explanations.AUDIT_UNAVAILABLE.reason"),
        impact: t("explanations.AUDIT_UNAVAILABLE.impact"),
        nextAction: t("explanations.AUDIT_UNAVAILABLE.nextAction"),
      };
    case ReasonCodeValue.LOCK_DRIFT:
      return {
        what: t("explanations.LOCK_DRIFT.what"),
        reason: t("explanations.LOCK_DRIFT.reason"),
        impact: t("explanations.LOCK_DRIFT.impact"),
        nextAction: t("explanations.LOCK_DRIFT.nextAction"),
      };
    case ReasonCodeValue.UNEXPECTED_FILE_CHANGES:
      return {
        what: t("explanations.UNEXPECTED_FILE_CHANGES.what"),
        reason: t("explanations.UNEXPECTED_FILE_CHANGES.reason"),
        impact: t("explanations.UNEXPECTED_FILE_CHANGES.impact"),
        nextAction: t("explanations.UNEXPECTED_FILE_CHANGES.nextAction"),
      };
    case ReasonCodeValue.GIT_POSITION_CHANGED:
      return {
        what: t("explanations.GIT_POSITION_CHANGED.what"),
        reason: t("explanations.GIT_POSITION_CHANGED.reason"),
        impact: t("explanations.GIT_POSITION_CHANGED.impact"),
        nextAction: t("explanations.GIT_POSITION_CHANGED.nextAction"),
      };
    case ReasonCodeValue.VERIFICATION_FAILED:
      return {
        what: t("explanations.VERIFICATION_FAILED.what"),
        reason: t("explanations.VERIFICATION_FAILED.reason"),
        impact: t("explanations.VERIFICATION_FAILED.impact"),
        nextAction: t("explanations.VERIFICATION_FAILED.nextAction"),
      };
    case ReasonCodeValue.ENGINE_CONTRACT_INVALID:
      return {
        what: t("explanations.ENGINE_CONTRACT_INVALID.what"),
        reason: t("explanations.ENGINE_CONTRACT_INVALID.reason"),
        impact: t("explanations.ENGINE_CONTRACT_INVALID.impact"),
        nextAction: t("explanations.ENGINE_CONTRACT_INVALID.nextAction"),
      };
    case ReasonCodeValue.ENGINE_REPORT_MISSING:
      return {
        what: t("explanations.ENGINE_REPORT_MISSING.what"),
        reason: t("explanations.ENGINE_REPORT_MISSING.reason"),
        impact: t("explanations.ENGINE_REPORT_MISSING.impact"),
        nextAction: t("explanations.ENGINE_REPORT_MISSING.nextAction"),
      };
    case ReasonCodeValue.OPERATION_FAILED:
      return {
        what: t("explanations.OPERATION_FAILED.what"),
        reason: t("explanations.OPERATION_FAILED.reason"),
        impact: t("explanations.OPERATION_FAILED.impact"),
        nextAction: t("explanations.OPERATION_FAILED.nextAction"),
      };
    case ReasonCodeValue.REVIEW_PREPARED:
      return {
        what: t("explanations.REVIEW_PREPARED.what"),
        reason: t("explanations.REVIEW_PREPARED.reason"),
        impact: t("explanations.REVIEW_PREPARED.impact"),
        nextAction: t("explanations.REVIEW_PREPARED.nextAction"),
      };
    case ReasonCodeValue.MIGRATION_APPLIED:
      return {
        what: t("explanations.MIGRATION_APPLIED.what"),
        reason: t("explanations.MIGRATION_APPLIED.reason"),
        impact: t("explanations.MIGRATION_APPLIED.impact"),
        nextAction: t("explanations.MIGRATION_APPLIED.nextAction"),
      };
    case ReasonCodeValue.MANUAL_ACTION_REQUIRED:
      return {
        what: t("explanations.MANUAL_ACTION_REQUIRED.what"),
        reason: t("explanations.MANUAL_ACTION_REQUIRED.reason"),
        impact: t("explanations.MANUAL_ACTION_REQUIRED.impact"),
        nextAction: t("explanations.MANUAL_ACTION_REQUIRED.nextAction"),
      };
  }
}
