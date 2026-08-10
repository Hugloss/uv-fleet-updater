import { describe, expect, it } from "vitest";

import { ContractValidationError, decodeContract } from "@/domain/api/contracts";

describe("API runtime contracts", () => {
  it("accepts a valid write payload", () => {
    expect(decodeContract("LocationRequest", { path: "/tmp/repositories" })).toEqual({ path: "/tmp/repositories" });
  });

  it("rejects missing required fields", () => {
    expect(() => decodeContract("LocationRequest", {})).toThrow(ContractValidationError);
  });

  it("rejects undeclared payload fields", () => {
    expect(() => decodeContract("LocationRequest", { path: "/tmp/repositories", extra: true })).toThrow(ContractValidationError);
  });
});
