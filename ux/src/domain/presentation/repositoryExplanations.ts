import { ReasonCode as ReasonCodeValue } from "@/domain/api/generated/enums";
import type { ReasonCode } from "@/domain/api/models";

export function explanationKeys(code: ReasonCode) {
  switch (code) {
    case ReasonCodeValue.EXCLUDED:
      return {
        what: "explanations.EXCLUDED.what",
        reason: "explanations.EXCLUDED.reason",
        impact: "explanations.EXCLUDED.impact",
        nextAction: "explanations.EXCLUDED.nextAction",
      } as const;
    case ReasonCodeValue.NOT_CHECKED:
      return {
        what: "explanations.NOT_CHECKED.what",
        reason: "explanations.NOT_CHECKED.reason",
        impact: "explanations.NOT_CHECKED.impact",
        nextAction: "explanations.NOT_CHECKED.nextAction",
      } as const;
    case ReasonCodeValue.READY:
      return {
        what: "explanations.READY.what",
        reason: "explanations.READY.reason",
        impact: "explanations.READY.impact",
        nextAction: "explanations.READY.nextAction",
      } as const;
    case ReasonCodeValue.READINESS_STALE:
      return {
        what: "explanations.READINESS_STALE.what",
        reason: "explanations.READINESS_STALE.reason",
        impact: "explanations.READINESS_STALE.impact",
        nextAction: "explanations.READINESS_STALE.nextAction",
      } as const;
    case ReasonCodeValue.DIRTY_WORKTREE:
      return {
        what: "explanations.DIRTY_WORKTREE.what",
        reason: "explanations.DIRTY_WORKTREE.reason",
        impact: "explanations.DIRTY_WORKTREE.impact",
        nextAction: "explanations.DIRTY_WORKTREE.nextAction",
      } as const;
    case ReasonCodeValue.UV_LOCK_MISSING:
      return {
        what: "explanations.UV_LOCK_MISSING.what",
        reason: "explanations.UV_LOCK_MISSING.reason",
        impact: "explanations.UV_LOCK_MISSING.impact",
        nextAction: "explanations.UV_LOCK_MISSING.nextAction",
      } as const;
    case ReasonCodeValue.TOOLING_REQUIRED:
      return {
        what: "explanations.TOOLING_REQUIRED.what",
        reason: "explanations.TOOLING_REQUIRED.reason",
        impact: "explanations.TOOLING_REQUIRED.impact",
        nextAction: "explanations.TOOLING_REQUIRED.nextAction",
      } as const;
    case ReasonCodeValue.REMOTE_AHEAD:
      return {
        what: "explanations.REMOTE_AHEAD.what",
        reason: "explanations.REMOTE_AHEAD.reason",
        impact: "explanations.REMOTE_AHEAD.impact",
        nextAction: "explanations.REMOTE_AHEAD.nextAction",
      } as const;
    case ReasonCodeValue.REMOTE_DIVERGED:
      return {
        what: "explanations.REMOTE_DIVERGED.what",
        reason: "explanations.REMOTE_DIVERGED.reason",
        impact: "explanations.REMOTE_DIVERGED.impact",
        nextAction: "explanations.REMOTE_DIVERGED.nextAction",
      } as const;
    case ReasonCodeValue.REMOTE_UNAVAILABLE:
      return {
        what: "explanations.REMOTE_UNAVAILABLE.what",
        reason: "explanations.REMOTE_UNAVAILABLE.reason",
        impact: "explanations.REMOTE_UNAVAILABLE.impact",
        nextAction: "explanations.REMOTE_UNAVAILABLE.nextAction",
      } as const;
    case ReasonCodeValue.DEPENDENCIES_UPDATED:
      return {
        what: "explanations.DEPENDENCIES_UPDATED.what",
        reason: "explanations.DEPENDENCIES_UPDATED.reason",
        impact: "explanations.DEPENDENCIES_UPDATED.impact",
        nextAction: "explanations.DEPENDENCIES_UPDATED.nextAction",
      } as const;
    case ReasonCodeValue.NO_UPDATES:
      return {
        what: "explanations.NO_UPDATES.what",
        reason: "explanations.NO_UPDATES.reason",
        impact: "explanations.NO_UPDATES.impact",
        nextAction: "explanations.NO_UPDATES.nextAction",
      } as const;
    case ReasonCodeValue.TESTS_FAILED:
      return {
        what: "explanations.TESTS_FAILED.what",
        reason: "explanations.TESTS_FAILED.reason",
        impact: "explanations.TESTS_FAILED.impact",
        nextAction: "explanations.TESTS_FAILED.nextAction",
      } as const;
    case ReasonCodeValue.VULNERABILITIES_FOUND:
      return {
        what: "explanations.VULNERABILITIES_FOUND.what",
        reason: "explanations.VULNERABILITIES_FOUND.reason",
        impact: "explanations.VULNERABILITIES_FOUND.impact",
        nextAction: "explanations.VULNERABILITIES_FOUND.nextAction",
      } as const;
    case ReasonCodeValue.AUDIT_UNAVAILABLE:
      return {
        what: "explanations.AUDIT_UNAVAILABLE.what",
        reason: "explanations.AUDIT_UNAVAILABLE.reason",
        impact: "explanations.AUDIT_UNAVAILABLE.impact",
        nextAction: "explanations.AUDIT_UNAVAILABLE.nextAction",
      } as const;
    case ReasonCodeValue.LOCK_DRIFT:
      return {
        what: "explanations.LOCK_DRIFT.what",
        reason: "explanations.LOCK_DRIFT.reason",
        impact: "explanations.LOCK_DRIFT.impact",
        nextAction: "explanations.LOCK_DRIFT.nextAction",
      } as const;
    case ReasonCodeValue.UNEXPECTED_FILE_CHANGES:
      return {
        what: "explanations.UNEXPECTED_FILE_CHANGES.what",
        reason: "explanations.UNEXPECTED_FILE_CHANGES.reason",
        impact: "explanations.UNEXPECTED_FILE_CHANGES.impact",
        nextAction: "explanations.UNEXPECTED_FILE_CHANGES.nextAction",
      } as const;
    case ReasonCodeValue.GIT_POSITION_CHANGED:
      return {
        what: "explanations.GIT_POSITION_CHANGED.what",
        reason: "explanations.GIT_POSITION_CHANGED.reason",
        impact: "explanations.GIT_POSITION_CHANGED.impact",
        nextAction: "explanations.GIT_POSITION_CHANGED.nextAction",
      } as const;
    case ReasonCodeValue.VERIFICATION_FAILED:
      return {
        what: "explanations.VERIFICATION_FAILED.what",
        reason: "explanations.VERIFICATION_FAILED.reason",
        impact: "explanations.VERIFICATION_FAILED.impact",
        nextAction: "explanations.VERIFICATION_FAILED.nextAction",
      } as const;
    case ReasonCodeValue.ENGINE_CONTRACT_INVALID:
      return {
        what: "explanations.ENGINE_CONTRACT_INVALID.what",
        reason: "explanations.ENGINE_CONTRACT_INVALID.reason",
        impact: "explanations.ENGINE_CONTRACT_INVALID.impact",
        nextAction: "explanations.ENGINE_CONTRACT_INVALID.nextAction",
      } as const;
    case ReasonCodeValue.ENGINE_REPORT_MISSING:
      return {
        what: "explanations.ENGINE_REPORT_MISSING.what",
        reason: "explanations.ENGINE_REPORT_MISSING.reason",
        impact: "explanations.ENGINE_REPORT_MISSING.impact",
        nextAction: "explanations.ENGINE_REPORT_MISSING.nextAction",
      } as const;
    case ReasonCodeValue.OPERATION_FAILED:
      return {
        what: "explanations.OPERATION_FAILED.what",
        reason: "explanations.OPERATION_FAILED.reason",
        impact: "explanations.OPERATION_FAILED.impact",
        nextAction: "explanations.OPERATION_FAILED.nextAction",
      } as const;
    case ReasonCodeValue.REVIEW_PREPARED:
      return {
        what: "explanations.REVIEW_PREPARED.what",
        reason: "explanations.REVIEW_PREPARED.reason",
        impact: "explanations.REVIEW_PREPARED.impact",
        nextAction: "explanations.REVIEW_PREPARED.nextAction",
      } as const;
    case ReasonCodeValue.MIGRATION_APPLIED:
      return {
        what: "explanations.MIGRATION_APPLIED.what",
        reason: "explanations.MIGRATION_APPLIED.reason",
        impact: "explanations.MIGRATION_APPLIED.impact",
        nextAction: "explanations.MIGRATION_APPLIED.nextAction",
      } as const;
    case ReasonCodeValue.MANUAL_ACTION_REQUIRED:
      return {
        what: "explanations.MANUAL_ACTION_REQUIRED.what",
        reason: "explanations.MANUAL_ACTION_REQUIRED.reason",
        impact: "explanations.MANUAL_ACTION_REQUIRED.impact",
        nextAction: "explanations.MANUAL_ACTION_REQUIRED.nextAction",
      } as const;
  }
}
