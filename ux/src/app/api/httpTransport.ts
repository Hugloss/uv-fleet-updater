import { ApiError, ApiUnavailableError } from "@/domain/api/ApiError";
import { decodeContract } from "@/domain/api/contracts";
import type { ReadRequestOptions } from "@/domain/api/ApiClient";

const API_ROOT = "/api";
const REQUEST_TIMEOUT_MS = 10_000;
const READ_RETRY_DELAYS_MS = [250, 750] as const;

export type ApiDecoder<Result> = (value: unknown) => Result;

export function readRequest<Result>(
  url: string,
  decode: ApiDecoder<Result>,
  options?: ReadRequestOptions,
): Promise<Result> {
  return request(url, decode, options?.signal === undefined ? {} : { signal: options.signal });
}

export async function request<Result>(
  url: string,
  decode: ApiDecoder<Result>,
  init: RequestInit = {},
): Promise<Result> {
  const method = (init.method ?? "GET").toUpperCase();
  const retryDelays = method === "GET" ? READ_RETRY_DELAYS_MS : [];
  for (let attempt = 0; ; attempt += 1) {
    try {
      return await requestOnce(url, decode, init);
    } catch (error) {
      if (!(error instanceof ApiUnavailableError)) throw error;
      const retryDelay = retryDelays[attempt];
      if (retryDelay === undefined) throw error;
      await delay(retryDelay);
    }
  }
}

export async function requestVoid(url: string, init: RequestInit): Promise<void> {
  await requestRaw(url, init, true);
}

async function requestOnce<Result>(
  url: string,
  decode: ApiDecoder<Result>,
  init: RequestInit,
): Promise<Result> {
  const response = await requestRaw(url, init, false);
  const raw = await response.text();
  return decode(parseJson(raw));
}

async function requestRaw(url: string, init: RequestInit, allowNoContent: boolean): Promise<Response> {
  const externalSignal = init.signal;
  const controller = new AbortController();
  const abortFromCaller = () => controller.abort();
  externalSignal?.addEventListener("abort", abortFromCaller, { once: true });
  const timeout = window.setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  try {
    const response = await fetch(`${API_ROOT}${url}`, {
      headers: { "Content-Type": "application/json" },
      ...init,
      signal: controller.signal,
    });
    if (!response.ok) throw await responseError(response);
    if (!allowNoContent && response.status === 204) {
      throw new ApiError("Expected response payload", 204, "INVALID_API_CONTRACT");
    }
    return response;
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (error instanceof DOMException && error.name === "AbortError") {
      if (externalSignal?.aborted) throw error;
      throw new ApiUnavailableError("UV Fleet backend did not respond in time", "BACKEND_TIMEOUT");
    }
    throw new ApiUnavailableError("UV Fleet backend is unavailable");
  } finally {
    externalSignal?.removeEventListener("abort", abortFromCaller);
    window.clearTimeout(timeout);
  }
}

async function responseError(response: Response): Promise<ApiError> {
  const raw = await response.text();
  const payload = decodeContract("ApiErrorResponse", parseJson(raw));
  return new ApiError(
    payload.message,
    response.status,
    payload.code,
    payload.retryable ?? false,
    payload.details ?? {},
    payload.request_id ?? response.headers.get("x-request-id"),
  );
}

function parseJson(raw: string): unknown {
  try {
    return JSON.parse(raw) as unknown;
  } catch {
    throw new ApiError("Backend returned invalid JSON", 0, "INVALID_API_CONTRACT");
  }
}

function delay(milliseconds: number): Promise<void> {
  return new Promise((resolve) => window.setTimeout(resolve, milliseconds));
}
