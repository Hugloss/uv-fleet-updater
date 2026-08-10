export type ReadScope =
  | "health"
  | "privacy"
  | "fleet"
  | "history-list"
  | "history-detail"
  | "history-list-more"
  | "locations"
  | "folder-browser"
  | "workflows"
  | "fleet-commands"
  | "fleet-security"
  | "migration-preview"
  | "dependency-campaign"
  | "python-campaign"
  | "dependency-group-campaign"
  | "fleet-run-events"
  | "fleet-run-detail";

export interface ReadToken {
  readonly id: number;
  readonly scope: ReadScope;
  readonly generation: number;
  readonly identity: string | null;
}

export type ReadExecutionResult<Value> =
  | { readonly outcome: "accepted"; readonly value: Value }
  | { readonly outcome: "superseded" };

type Listener = () => void;

interface ActiveRead {
  readonly token: ReadToken;
  readonly controller: AbortController;
}

export class ReadController {
  private nextId = 0;
  private readonly active = new Map<ReadScope, ActiveRead>();
  private readonly generations = new Map<ReadScope, number>();
  private readonly identities = new Map<ReadScope, string | null>();
  private readonly listeners = new Map<ReadScope, Set<Listener>>();

  setIdentity(scope: ReadScope, identity: string | null): void {
    const previous = this.identities.get(scope);
    if (previous === identity) return;
    this.identities.set(scope, identity);
    if (previous !== undefined) this.supersede(scope);
  }

  invalidate(scope: ReadScope): void {
    this.supersede(scope);
    this.emit(scope);
  }

  cancel(scope: ReadScope): void {
    this.supersede(scope);
  }

  invalidateMany(scopes: readonly ReadScope[]): void {
    for (const scope of scopes) this.invalidate(scope);
  }

  revision(scope: ReadScope): number {
    return this.generation(scope);
  }

  subscribe(scope: ReadScope, listener: Listener): () => void {
    const listeners = this.listeners.get(scope) ?? new Set<Listener>();
    listeners.add(listener);
    this.listeners.set(scope, listeners);
    return () => listeners.delete(listener);
  }

  isCurrent(token: ReadToken): boolean {
    const active = this.active.get(token.scope);
    return active?.token.id === token.id && this.generation(token.scope) === token.generation;
  }

  async execute<Value>(
    scope: ReadScope,
    identity: string | null,
    read: (signal: AbortSignal) => Promise<Value>,
  ): Promise<ReadExecutionResult<Value>> {
    this.setIdentity(scope, identity);
    const active = this.claim(scope, identity);
    try {
      const value = await read(active.controller.signal);
      return this.isCurrent(active.token) && !active.controller.signal.aborted
        ? { outcome: "accepted", value }
        : { outcome: "superseded" };
    } catch (error) {
      if (!this.isCurrent(active.token) || active.controller.signal.aborted) return { outcome: "superseded" };
      throw error;
    } finally {
      this.release(active.token);
    }
  }

  private claim(scope: ReadScope, identity: string | null): ActiveRead {
    this.abortActive(scope);
    const token = { id: ++this.nextId, scope, generation: this.generation(scope), identity } satisfies ReadToken;
    const active = { token, controller: new AbortController() } satisfies ActiveRead;
    this.active.set(scope, active);
    return active;
  }

  private release(token: ReadToken): void {
    if (this.active.get(token.scope)?.token.id === token.id) this.active.delete(token.scope);
  }

  private generation(scope: ReadScope): number {
    return this.generations.get(scope) ?? 0;
  }

  private supersede(scope: ReadScope): void {
    this.generations.set(scope, this.generation(scope) + 1);
    this.abortActive(scope);
  }

  private abortActive(scope: ReadScope): void {
    this.active.get(scope)?.controller.abort();
  }

  private emit(scope: ReadScope): void {
    this.listeners.get(scope)?.forEach((listener) => listener());
  }
}
