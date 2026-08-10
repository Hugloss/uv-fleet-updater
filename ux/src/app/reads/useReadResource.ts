import { useCallback, useEffect, useRef, useState } from "react";

import { useReadController } from "@/app/ApiClientProvider";
import { recordReadFailure } from "@/app/reads/recordReadFailure";
import type { ReadScope } from "@/domain/concurrency/ReadController";
import {
  beginRead,
  completeRead,
  failRead,
  idleReadResource,
  type ReadResource,
} from "@/domain/reads/ReadResource";
import { contentRevision } from "@/domain/reads/readRevision";

export interface ReadResourceOptions<Value> {
  readonly scope: ReadScope;
  readonly source: string;
  readonly identity?: string | null;
  readonly enabled?: boolean;
  readonly auto?: boolean;
  readonly refreshToken?: number;
  readonly pollIntervalMs?: number;
  readonly shouldPoll?: (value: Value) => boolean;
  readonly errorMessage: string;
  readonly request: (signal: AbortSignal) => Promise<Value>;
  readonly revision?: (value: Value) => string;
}

export interface ReadResourceHandle<Value> {
  readonly resource: ReadResource<Value>;
  refresh(): Promise<Value | null>;
  clear(): void;
}

export function useReadResource<Value>(options: ReadResourceOptions<Value>): ReadResourceHandle<Value> {
  const reads = useReadController();
  const enabled = options.enabled ?? true;
  const auto = options.auto ?? true;
  const identity = options.identity ?? null;
  const [resource, setResource] = useState<ReadResource<Value>>(() => idleReadResource<Value>());
  const [invalidationRevision, setInvalidationRevision] = useState(() => reads.revision(options.scope));
  const previousIdentity = useRef(identity);

  useEffect(() => reads.subscribe(options.scope, () => setInvalidationRevision(reads.revision(options.scope))), [options.scope, reads]);
  useEffect(() => {
    const identityChanged = previousIdentity.current !== identity;
    previousIdentity.current = identity;
    reads.setIdentity(options.scope, identity);
    if (identityChanged) setResource(idleReadResource<Value>());
    return () => reads.cancel(options.scope);
  }, [identity, options.scope, reads]);
  useEffect(() => {
    if (!enabled) reads.cancel(options.scope);
  }, [enabled, options.scope, reads]);

  const refresh = useCallback(async () => {
    if (!enabled) return null;
    setResource((current) => beginRead(current));
    try {
      const execution = await reads.execute(options.scope, identity, options.request);
      if (execution.outcome === "superseded") return null;
      const value = execution.value;
      const revision = (options.revision ?? contentRevision)(value);
      setResource(completeRead(value, revision, execution.causalityRevision, new Date().toISOString()));
      return value;
    } catch (error) {
      const failure = recordReadFailure(
        options.source,
        error,
        options.errorMessage,
        options.scope,
        reads.causality.current(),
      );
      setResource((current) => failRead(current, failure));
      return null;
    }
  }, [enabled, identity, options.errorMessage, options.request, options.revision, options.scope, options.source, reads]);

  useEffect(() => {
    if (enabled && auto) void refresh();
  }, [auto, enabled, invalidationRevision, options.refreshToken, refresh]);

  useEffect(() => {
    const interval = options.pollIntervalMs;
    if (!enabled || interval === undefined || resource.data === null) return;
    if (options.shouldPoll !== undefined && !options.shouldPoll(resource.data)) return;
    const timer = window.setTimeout(() => void refresh(), interval);
    return () => window.clearTimeout(timer);
  }, [enabled, options.pollIntervalMs, options.shouldPoll, refresh, resource.data]);

  const clear = useCallback(() => {
    reads.invalidate(options.scope);
    setResource(idleReadResource<Value>());
  }, [options.scope, reads]);

  return { resource, refresh, clear };
}
