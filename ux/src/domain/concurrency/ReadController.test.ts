import { describe, expect, it } from "vitest";

import { ReadController } from "@/domain/concurrency/ReadController";

describe("ReadController", () => {
  it("accepts only the newest result for the same read scope", async () => {
    const controller = new ReadController();
    let finishOld!: (value: string) => void;
    const oldRead = controller.execute("history-detail", "run-a", () => new Promise<string>((resolve) => { finishOld = resolve; }));
    const newRead = controller.execute("history-detail", "run-b", async () => "run-b-detail");

    await expect(newRead).resolves.toEqual({ outcome: "accepted", value: "run-b-detail", causalityRevision: 0 });
    finishOld("run-a-detail");
    await expect(oldRead).resolves.toEqual({ outcome: "superseded" });
  });

  it("aborts transport work when a read scope is invalidated", async () => {
    const controller = new ReadController();
    let observedAbort = false;
    const pending = controller.execute("folder-browser", "folder-a", (signal) => new Promise<string>((resolve) => {
      signal.addEventListener("abort", () => { observedAbort = true; resolve("late"); }, { once: true });
    }));

    controller.invalidate("folder-browser");
    await expect(pending).resolves.toEqual({ outcome: "superseded" });
    expect(observedAbort).toBe(true);
  });

  it("rejects a canceled result even when transport ignores AbortSignal", async () => {
    const controller = new ReadController();
    let finish!: (value: string) => void;
    const pending = controller.execute("fleet", null, () => new Promise<string>((resolve) => { finish = resolve; }));

    controller.cancel("fleet");
    finish("late fleet");

    await expect(pending).resolves.toEqual({ outcome: "superseded" });
  });

  it("allows independent read scopes to progress concurrently", async () => {
    const controller = new ReadController();
    const fleet = controller.execute("fleet", null, async () => "fleet");
    const health = controller.execute("health", null, async () => "health");
    await expect(Promise.all([fleet, health])).resolves.toEqual([
      { outcome: "accepted", value: "fleet", causalityRevision: 0 },
      { outcome: "accepted", value: "health", causalityRevision: 0 },
    ]);
  });

  it("rejects a pre-write read after causal invalidation", async () => {
    const controller = new ReadController();
    let finish!: (value: string) => void;
    const oldRead = controller.execute("fleet", null, () => new Promise<string>((resolve) => { finish = resolve; }));

    controller.causality.observe(4);
    controller.invalidate("fleet", 4);
    finish("old fleet");
    await expect(oldRead).resolves.toEqual({ outcome: "superseded" });

    await expect(controller.execute("fleet", null, async () => "new fleet")).resolves.toEqual({
      outcome: "accepted",
      value: "new fleet",
      causalityRevision: 4,
    });
  });
});
