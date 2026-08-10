import schemasJson from "@/domain/api/generated/contracts.json";
import type { components } from "@/domain/api/generated/schema";

export type ApiContractName = keyof components["schemas"];
type SchemaName = ApiContractName;
type JsonRecord = Record<string, unknown>;

export class ContractValidationError extends Error {
  constructor(readonly contract: string, readonly path: string, readonly reason: string) {
    super(`Invalid ${contract} payload at ${path}: ${reason}`);
    this.name = "ContractValidationError";
  }
}

const schemas: JsonRecord = schemasJson as JsonRecord;

export function decodeContract<Name extends SchemaName>(name: Name, value: unknown): components["schemas"][Name] {
  validateSchema(requireRecordSchema(name), value, "$", name, new Set());
  return value as components["schemas"][Name];
}

export function decodeContractArray<Name extends SchemaName>(name: Name, value: unknown): components["schemas"][Name][] {
  if (!Array.isArray(value)) fail(name, "$", "expected array");
  value.forEach((item, index) => validateSchema(requireRecordSchema(name), item, `$[${index}]`, name, new Set()));
  return value as components["schemas"][Name][];
}

export function assertContract<Name extends SchemaName>(name: Name, value: unknown): void {
  validateSchema(requireRecordSchema(name), value, "$", name, new Set());
}

function validateSchema(
  schema: JsonRecord,
  value: unknown,
  path: string,
  contract: string,
  refStack: Set<string>,
): void {
  const reference = stringField(schema, "$ref");
  if (reference !== null) {
    validateReference(reference, value, path, contract, refStack);
    return;
  }
  if (validateUnion(schema, value, path, contract, refStack)) return;
  validateConstAndEnum(schema, value, path, contract);
  const kind = stringField(schema, "type");
  if (kind === "null") {
    if (value !== null) fail(contract, path, "expected null");
    return;
  }
  if (kind === "string") return validateString(schema, value, path, contract);
  if (kind === "integer" || kind === "number") return validateNumber(schema, value, path, contract, kind === "integer");
  if (kind === "boolean") {
    if (typeof value !== "boolean") fail(contract, path, "expected boolean");
    return;
  }
  if (kind === "array") return validateArray(schema, value, path, contract, refStack);
  if (kind === "object" || isRecord(schema.properties)) return validateObject(schema, value, path, contract, refStack);
}

function validateReference(reference: string, value: unknown, path: string, contract: string, refStack: Set<string>): void {
  const prefix = "#/components/schemas/";
  if (!reference.startsWith(prefix)) fail(contract, path, `unsupported reference ${reference}`);
  const name = reference.slice(prefix.length);
  if (refStack.has(name)) return;
  const nextStack = new Set(refStack);
  nextStack.add(name);
  validateSchema(requireRecordSchema(name), value, path, contract, nextStack);
}

function validateUnion(schema: JsonRecord, value: unknown, path: string, contract: string, refStack: Set<string>): boolean {
  const options = Array.isArray(schema.anyOf) ? schema.anyOf : Array.isArray(schema.oneOf) ? schema.oneOf : null;
  if (options === null) return false;
  const valid = options.some((candidate) => {
    if (!isRecord(candidate)) return false;
    try {
      validateSchema(candidate, value, path, contract, refStack);
      return true;
    } catch (error) {
      if (error instanceof ContractValidationError) return false;
      throw error;
    }
  });
  if (!valid) fail(contract, path, "matched no allowed shape");
  return true;
}

function validateConstAndEnum(schema: JsonRecord, value: unknown, path: string, contract: string): void {
  if (Object.hasOwn(schema, "const") && value !== schema.const) fail(contract, path, "did not match required constant");
  if (Array.isArray(schema.enum) && !schema.enum.includes(value)) fail(contract, path, "was not an allowed enum value");
}

function validateString(schema: JsonRecord, value: unknown, path: string, contract: string): void {
  if (typeof value !== "string") fail(contract, path, "expected string");
  const min = numberField(schema, "minLength");
  const max = numberField(schema, "maxLength");
  if (min !== null && value.length < min) fail(contract, path, `must contain at least ${min} characters`);
  if (max !== null && value.length > max) fail(contract, path, `must contain at most ${max} characters`);
  const format = stringField(schema, "format");
  if (format === "date-time" && Number.isNaN(Date.parse(value))) fail(contract, path, "expected date-time string");
}

function validateNumber(schema: JsonRecord, value: unknown, path: string, contract: string, integer: boolean): void {
  if (typeof value !== "number" || !Number.isFinite(value)) fail(contract, path, "expected finite number");
  if (integer && !Number.isInteger(value)) fail(contract, path, "expected integer");
  const min = numberField(schema, "minimum");
  const max = numberField(schema, "maximum");
  if (min !== null && value < min) fail(contract, path, `must be >= ${min}`);
  if (max !== null && value > max) fail(contract, path, `must be <= ${max}`);
}

function validateArray(schema: JsonRecord, value: unknown, path: string, contract: string, refStack: Set<string>): void {
  if (!Array.isArray(value)) fail(contract, path, "expected array");
  const min = numberField(schema, "minItems");
  const max = numberField(schema, "maxItems");
  if (min !== null && value.length < min) fail(contract, path, `must contain at least ${min} items`);
  if (max !== null && value.length > max) fail(contract, path, `must contain at most ${max} items`);
  if (!isRecord(schema.items)) return;
  value.forEach((item, index) => validateSchema(schema.items as JsonRecord, item, `${path}[${index}]`, contract, refStack));
}

function validateObject(schema: JsonRecord, value: unknown, path: string, contract: string, refStack: Set<string>): void {
  if (!isRecord(value)) fail(contract, path, "expected object");
  const properties = isRecord(schema.properties) ? schema.properties : {};
  const propertyNames = isRecord(schema.propertyNames) ? schema.propertyNames : null;
  const required = Array.isArray(schema.required) ? schema.required.filter((item): item is string => typeof item === "string") : [];
  required.forEach((key) => {
    if (!Object.hasOwn(value, key)) fail(contract, `${path}.${key}`, "missing required property");
  });
  for (const [key, item] of Object.entries(value)) {
    if (propertyNames !== null) validateSchema(propertyNames, key, `${path}.${key}`, contract, refStack);
    const propertySchema = properties[key];
    if (isRecord(propertySchema)) {
      validateSchema(propertySchema, item, `${path}.${key}`, contract, refStack);
      continue;
    }
    const additional = schema.additionalProperties;
    if (isRecord(additional)) validateSchema(additional, item, `${path}.${key}`, contract, refStack);
    else if (additional !== true) fail(contract, `${path}.${key}`, "unexpected property");
  }
}

function requireRecordSchema(name: string): JsonRecord {
  const schema = schemas[name];
  if (!isRecord(schema)) throw new Error(`Unknown API contract: ${name}`);
  return schema;
}

function stringField(record: JsonRecord, key: string): string | null {
  const value = record[key];
  return typeof value === "string" ? value : null;
}

function numberField(record: JsonRecord, key: string): number | null {
  const value = record[key];
  return typeof value === "number" ? value : null;
}

function isRecord(value: unknown): value is JsonRecord {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function fail(contract: string, path: string, reason: string): never {
  throw new ContractValidationError(contract, path, reason);
}
