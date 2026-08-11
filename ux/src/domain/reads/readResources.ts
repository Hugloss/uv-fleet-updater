import type { MutationScope } from "@/domain/concurrency/MutationController";
import type { ReadScope } from "@/domain/concurrency/ReadController";

/** Canonical data resources. Reads consume them; mutations invalidate them. */
export type ReadResource =
  | "runtime-health"
  | "privacy"
  | "fleet-projection"
  | "run-history"
  | "locations"
  | "filesystem"
  | "workflow-state"
  | "security-projection"
  | "migration-projection"
  | "campaign-projection"
  | "recovery-state";

const READ_RESOURCES: Readonly<Record<ReadScope, readonly ReadResource[]>> = {
  health: ["runtime-health"],
  privacy: ["privacy"],
  fleet: ["fleet-projection"],
  "history-list": ["run-history"],
  "history-detail": ["run-history"],
  "history-list-more": ["run-history"],
  locations: ["locations"],
  "folder-browser": ["filesystem"],
  workflows: ["workflow-state"],
  "fleet-commands": ["fleet-projection"],
  "fleet-security": ["security-projection", "fleet-projection"],
  "migration-preview": ["migration-projection", "fleet-projection"],
  "dependency-campaign": ["campaign-projection", "fleet-projection"],
  "python-campaign": ["campaign-projection", "fleet-projection"],
  "dependency-group-campaign": ["campaign-projection", "fleet-projection"],
  "fleet-run-events": ["run-history"],
  "fleet-run-detail": ["run-history"],
  recovery: ["recovery-state", "run-history"],
};

const MUTATION_RESOURCES: Readonly<Record<MutationScope, readonly ReadResource[]>> = {
  "fleet-run": ["fleet-projection", "run-history", "workflow-state", "security-projection"],
  locations: ["locations", "fleet-projection", "runtime-health", "migration-projection"],
  repositories: ["fleet-projection", "security-projection", "campaign-projection"],
  workflows: ["workflow-state"],
  recovery: ["recovery-state", "run-history"],
};

export function resourcesInvalidatedByMutation(scope: MutationScope): readonly ReadResource[] {
  return MUTATION_RESOURCES[scope];
}

export function readScopesForResources(resources: readonly ReadResource[]): readonly ReadScope[] {
  const invalidated = new Set(resources);
  return (Object.keys(READ_RESOURCES) as ReadScope[]).filter((scope) =>
    READ_RESOURCES[scope].some((resource) => invalidated.has(resource)),
  );
}

export function resourcesForReadScope(scope: ReadScope): readonly ReadResource[] {
  return READ_RESOURCES[scope];
}
