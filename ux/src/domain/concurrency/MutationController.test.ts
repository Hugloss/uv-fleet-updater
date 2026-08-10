import { describe, expect, it } from "vitest";

import { MutationBusyError, MutationController, MutationSupersededError } from "@/domain/concurrency/MutationController";

describe("MutationController", () => {
  it("admits only one synchronous write at a time", async () => {
    const controller = new MutationController();
    let release!: () => void;
    const pending = controller.execute("locations", () => new Promise<void>((resolve) => { release = resolve; }));

    await expect(controller.execute("repositories", async () => undefined)).rejects.toBeInstanceOf(MutationBusyError);
    release();
    await pending;
    expect(controller.getSnapshot()).toBe(false);
  });

  it("rejects a completed response after its selection identity changes", async () => {
    const controller = new MutationController();
    controller.setIdentity("workflows", "workflow-a");
    let finish!: (value: string) => void;
    const pending = controller.execute("workflows", () => new Promise<string>((resolve) => { finish = resolve; }));

    controller.setIdentity("workflows", "workflow-b");
    finish("old response");

    await expect(pending).rejects.toBeInstanceOf(MutationSupersededError);
    expect(controller.getSnapshot()).toBe(false);
  });

  it("does not invalidate an action when the same identity is observed again", async () => {
    const controller = new MutationController();
    controller.setIdentity("repositories", "repo-a");
    const pending = controller.execute("repositories", async () => "saved");
    controller.setIdentity("repositories", "repo-a");
    await expect(pending).resolves.toBe("saved");
  });
});
