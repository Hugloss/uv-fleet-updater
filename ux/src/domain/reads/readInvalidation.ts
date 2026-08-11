import type { MutationScope } from "@/domain/concurrency/MutationController";
import type { ReadScope } from "@/domain/concurrency/ReadController";

const INVALIDATIONS: Readonly<Record<MutationScope, readonly ReadScope[]>> = {
  "fleet-run": ["fleet", "history-list", "history-list-more", "fleet-commands", "fleet-security", "workflows"],
  locations: ["locations", "fleet", "health", "migration-preview"],
  repositories: ["fleet", "fleet-security", "dependency-campaign", "python-campaign", "dependency-group-campaign"],
  workflows: ["workflows"],
  recovery: ["recovery", "history-list", "history-list-more", "history-detail"],
};

export function readScopesInvalidatedByMutation(scope: MutationScope): readonly ReadScope[] {
  return INVALIDATIONS[scope];
}
