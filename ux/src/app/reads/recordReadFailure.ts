import { appDiagnosticStore } from "@/app/diagnostics/appDiagnosticStore";
import { ApiError } from "@/domain/api/ApiError";
import type { ReadFailure } from "@/domain/reads/ReadResource";

export function recordReadFailure(source: string, error: unknown, message: string): ReadFailure {
  const diagnostic = appDiagnosticStore.record({ source, error });
  return {
    diagnosticId: diagnostic.id,
    message,
    recoverable: !(error instanceof ApiError) || error.retryable,
  };
}
