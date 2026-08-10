export type MutationScope = "fleet-run" | "locations" | "repositories" | "workflows";

export interface MutationToken {
  readonly id: number;
  readonly scope: MutationScope;
  readonly generation: number;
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
  private readonly generations = new Map<MutationScope, number>();
  private readonly identities = new Map<MutationScope, string | null>();
  private readonly listeners = new Set<Listener>();

  readonly subscribe = (listener: Listener): (() => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };

  readonly getSnapshot = (): boolean => this.active !== null;

  setIdentity(scope: MutationScope, identity: string | null): void {
    const previous = this.identities.get(scope);
    if (previous === identity) return;
    this.identities.set(scope, identity);
    if (previous !== undefined) this.invalidate(scope);
  }

  invalidate(scope: MutationScope): void {
    this.generations.set(scope, this.generation(scope) + 1);
  }

  isCurrent(token: MutationToken): boolean {
    return this.active?.id === token.id && this.generation(token.scope) === token.generation;
  }

  async execute<Result>(scope: MutationScope, mutation: () => Promise<Result>): Promise<Result> {
    const token = this.acquire(scope);
    try {
      const result = await mutation();
      if (!this.isCurrent(token)) throw new MutationSupersededError(scope);
      return result;
    } finally {
      this.release(token);
    }
  }

  private acquire(scope: MutationScope): MutationToken {
    if (this.active !== null) throw new MutationBusyError();
    const token = { id: ++this.nextId, scope, generation: this.generation(scope) } satisfies MutationToken;
    this.active = token;
    this.emit();
    return token;
  }

  private release(token: MutationToken): void {
    if (this.active?.id !== token.id) return;
    this.active = null;
    this.emit();
  }

  private generation(scope: MutationScope): number {
    return this.generations.get(scope) ?? 0;
  }

  private emit(): void {
    this.listeners.forEach((listener) => listener());
  }
}
