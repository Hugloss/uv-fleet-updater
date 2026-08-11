import type { MutationScope } from "@/domain/concurrency/MutationController";
import type { ReadScope } from "@/domain/concurrency/ReadController";
import {
  readScopesForResources,
  resourcesInvalidatedByMutation,
} from "@/domain/reads/readResources";

/** Derive invalidated read scopes from canonical data-resource dependencies. */
export function readScopesInvalidatedByMutation(scope: MutationScope): readonly ReadScope[] {
  return readScopesForResources(resourcesInvalidatedByMutation(scope));
}
