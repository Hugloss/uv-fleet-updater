import { CausalityClock, type CausalityRevision } from "@/domain/concurrency/CausalityClock";
import { ConcurrencyGeneration } from "@/domain/concurrency/ConcurrencyGeneration";

export type MutationScope = "fleet-run" | "locations" | "repositories" | "workflows" | "recovery";

export interface MutationToken {
  readonly id: number;
  readonly scope: MutationScope;
  readonly generation: number;
}

export interface MutationExecution<Value> {
  readonly value: Value;
  readonly causalityRevision: CausalityRevision;
}

type Listener = () => void;

export class MutationBusyError extends Error {
  constructor() {
    super("Another mutation is already in progress");
    this.name = "MutationBusyError";
  }
}

export class MutationSupersededError extends Error {
  constructor(readonly scope: MutationScope) {
    super(`Mutation result for ${scope} was superseded by newer UI context`);
    this.name = "MutationSupersededError";
  }
}

export class MutationController {
  private nextId = 0;
  private active: MutationToken | null = null;
  private readonly generations = new ConcurrencyGeneration<MutationScope>();
  private readonly listeners = new Set<Listener>();

  constructor(readonly causality: CausalityClock = new CausalityClock()) {}

  readonly subscribe = (listener: Listener): (() => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };

  readonly getSnapshot = (): boolean => this.active !== null;

  setIdentity(scope: MutationScope, identity: string | null): void {
    this.generations.setIdentity(scope, identity);
  }

  invalidate(scope: MutationScope): void {
    this.generations.invalidate(scope);
  }

  isCurrent(token: MutationToken): boolean {
    return this.active?.id === token.id && this.generations.isCurrent(token);
  }

  async execute<Result>(
    scope: MutationScope,
    mutation: () => Promise<Result>,
  ): Promise<MutationExecution<Result>> {
    const token = this.acquire(scope);
    try {
      const value = await mutation();
      if (!this.isCurrent(token)) throw new MutationSupersededError(scope);
      return { value, causalityRevision: this.causality.advance() };
    } finally {
      this.release(token);
    }
  }

  private acquire(scope: MutationScope): MutationToken {
    if (this.active !== null) throw new MutationBusyError();
    const token = {
      id: ++this.nextId,
      scope,
      generation: this.generations.current(scope),
    } satisfies MutationToken;
    this.active = token;
    this.emit();
    return token;
  }

  private release(token: MutationToken): void {
    if (this.active?.id !== token.id) return;
    this.active = null;
    this.emit();
  }

  private emit(): void {
    this.listeners.forEach((listener) => listener());
  }
}
