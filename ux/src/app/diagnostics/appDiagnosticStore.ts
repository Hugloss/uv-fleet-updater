import { ApiError } from "@/domain/api/ApiError";
import { redactDiagnosticText } from "@/app/diagnostics/diagnosticRedaction";

const MAX_DIAGNOSTICS = 50;

type Listener = () => void;

export interface AppDiagnostic {
  readonly id: string;
  readonly source: string;
  readonly code: string;
  readonly message: string;
  readonly firstSeenAt: string;
  readonly lastSeenAt: string;
  readonly occurrences: number;
  readonly recoverable: boolean;
}

interface DiagnosticInput {
  readonly source: string;
  readonly error: unknown;
}

class AppDiagnosticStore {
  private nextId = 0;
  private records: readonly AppDiagnostic[] = [];
  private readonly listeners = new Set<Listener>();

  readonly subscribe = (listener: Listener): (() => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };

  readonly getSnapshot = (): readonly AppDiagnostic[] => this.records;

  record(input: DiagnosticInput): AppDiagnostic {
    const normalized = normalizeDiagnostic(input);
    const existing = this.records.find((item) => sameDiagnostic(item, normalized));
    const now = new Date().toISOString();
    if (existing !== undefined) {
      const updated = { ...existing, lastSeenAt: now, occurrences: existing.occurrences + 1 } satisfies AppDiagnostic;
      this.records = [updated, ...this.records.filter((item) => item.id !== existing.id)];
      this.emit();
      return updated;
    }

    const created = {
      id: `diag-${++this.nextId}`,
      source: normalized.source,
      code: normalized.code,
      message: normalized.message,
      firstSeenAt: now,
      lastSeenAt: now,
      occurrences: 1,
      recoverable: normalized.recoverable,
    } satisfies AppDiagnostic;
    this.records = [created, ...this.records].slice(0, MAX_DIAGNOSTICS);
    this.emit();
    return created;
  }

  clear(): void {
    if (this.records.length === 0) return;
    this.records = [];
    this.emit();
  }

  private emit(): void {
    this.listeners.forEach((listener) => listener());
  }
}

interface NormalizedDiagnostic {
  readonly source: string;
  readonly code: string;
  readonly message: string;
  readonly recoverable: boolean;
}

function normalizeDiagnostic(input: DiagnosticInput): NormalizedDiagnostic {
  const error = input.error;
  if (error instanceof ApiError) {
    return {
      source: input.source,
      code: error.code,
      message: redactDiagnosticText(error.message),
      recoverable: error.retryable,
    };
  }
  if (error instanceof Error) {
    return {
      source: input.source,
      code: error.name || "APPLICATION_ERROR",
      message: redactDiagnosticText(error.message),
      recoverable: false,
    };
  }
  return {
    source: input.source,
    code: "UNKNOWN_ERROR",
    message: "An unknown application error was handled",
    recoverable: false,
  };
}

function sameDiagnostic(left: AppDiagnostic, right: NormalizedDiagnostic): boolean {
  return left.source === right.source && left.code === right.code && left.message === right.message;
}

export const appDiagnosticStore = new AppDiagnosticStore();
