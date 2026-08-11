import { appDiagnosticStore } from "@/app/diagnostics/appDiagnosticStore";
import { request, requestVoid, type ApiDecoder } from "@/app/api/httpTransport";
import { ApiError } from "@/domain/api/ApiError";
import { assertContract, type ApiContractName } from "@/domain/api/contracts";
import {
  MutationBusyError,
  MutationSupersededError,
  type MutationController,
  type MutationScope,
} from "@/domain/concurrency/MutationController";
import type { WriteCommandResult } from "@/domain/mutations/WriteCommandResult";

export function writeWithBody<Result>(
  mutations: MutationController,
  scope: MutationScope,
  url: string,
  method: "POST" | "PUT" | "DELETE",
  requestContract: ApiContractName,
  body: unknown,
  decode: ApiDecoder<Result>,
): Promise<WriteCommandResult<Result>> {
  return writeCommand(mutations, scope, url, method, async () => {
    assertContract(requestContract, body);
    return request(url, decode, { method, body: JSON.stringify(body) });
  });
}

export function writeVoid(
  mutations: MutationController,
  scope: MutationScope,
  url: string,
): Promise<WriteCommandResult<void>> {
  return writeCommand(mutations, scope, url, "DELETE", () => requestVoid(url, { method: "DELETE" }));
}

export function writeRequest<Result>(
  mutations: MutationController,
  scope: MutationScope,
  url: string,
  method: "POST" | "PUT" | "DELETE",
  decode: ApiDecoder<Result>,
): Promise<WriteCommandResult<Result>> {
  return writeCommand(mutations, scope, url, method, () => request(url, decode, { method }));
}

async function writeCommand<Result>(
  mutations: MutationController,
  scope: MutationScope,
  url: string,
  method: "POST" | "PUT" | "DELETE",
  command: () => Promise<Result>,
): Promise<WriteCommandResult<Result>> {
  try {
    const execution = await mutations.execute(scope, command);
    return {
      outcome: "saved",
      value: execution.value,
      causalityRevision: execution.causalityRevision,
    };
  } catch (error) {
    if (error instanceof MutationSupersededError) return { outcome: "superseded", scope: error.scope };
    const diagnostic = appDiagnosticStore.record({
      source: `${method} ${url}`,
      error,
      scope,
      causalityRevision: mutations.causality.current(),
    });
    if (isStaleWrite(error)) return { outcome: "stale", diagnosticId: diagnostic.id };
    return { outcome: "write-error", diagnosticId: diagnostic.id, recoverable: isRecoverableWrite(error) };
  }
}

function isStaleWrite(error: unknown): boolean {
  return error instanceof ApiError && error.status === 409 && !error.retryable;
}

function isRecoverableWrite(error: unknown): boolean {
  return error instanceof MutationBusyError || (error instanceof ApiError && error.retryable);
}
