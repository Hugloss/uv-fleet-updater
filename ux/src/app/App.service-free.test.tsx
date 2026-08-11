import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { FleetSnapshot } from "@/domain/api/models";
import { i18n } from "@/i18n/setup";
import { renderServiceFreeApp } from "@/testing/renderServiceFreeApp";

describe("service-free app fixture", () => {
  beforeEach(async () => {
    window.history.replaceState({}, "", "/");
    await i18n.changeLanguage("en");
  });

  it("runs navigation, edit and save without a backend", async () => {
    const fetchSpy = vi.fn();
    vi.stubGlobal("fetch", fetchSpy);
    const fixture = renderServiceFreeApp({ locations: ["/workspace/base"], browsePath: "/workspace/new" });

    fireEvent.click(await screen.findByRole("button", { name: "Settings" }));
    await screen.findByRole("heading", { name: "Settings" });
    fireEvent.click(screen.getByRole("button", { name: "Add folder" }));
    fireEvent.click(await screen.findByRole("button", { name: "Use this folder" }));

    await waitFor(() => expect(fixture.client.state.locations).toContain("/workspace/new"));
    expect(await screen.findByText("/workspace/new")).toBeTruthy();
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("keeps the newest fleet refresh when an older read finishes later", async () => {
    const fixture = renderServiceFreeApp({ fleet: fleetSnapshot("initial", 2) });
    await screen.findByRole("heading", { name: "Keep your repositories healthy" });
    await waitFor(() => expect(readyValue()).toBe("2"));
    const baselineReads = fixture.client.state.fleetReads;
    fixture.client.queueFleetRead(fleetSnapshot("old", 3), 80);
    fixture.client.queueFleetRead(fleetSnapshot("new", 9), 5);

    const refresh = screen.getByRole("button", { name: "Refresh" });
    fireEvent.click(refresh);
    await waitFor(() => expect(fixture.client.state.fleetReads).toBeGreaterThan(baselineReads));
    fireEvent.click(refresh);

    await waitFor(() => expect(readyValue()).toBe("9"));
    await new Promise((resolve) => window.setTimeout(resolve, 100));
    expect(readyValue()).toBe("9");
  });

  it("keeps previously confirmed fleet data usable when refresh fails", async () => {
    const fixture = renderServiceFreeApp({ fleet: fleetSnapshot("stable", 4) });
    await screen.findByRole("heading", { name: "Keep your repositories healthy" });
    await waitFor(() => expect(readyValue()).toBe("4"));
    fixture.client.queueFleetFailure("temporary fixture failure", 5);

    fireEvent.click(screen.getByRole("button", { name: "Refresh" }));

    expect(await screen.findByText("Showing previously loaded data")).toBeTruthy();
    expect(readyValue()).toBe("4");
  });
});

function fleetSnapshot(id: string, ready: number): FleetSnapshot {
  return {
    attention: { action_required: 0, groups: [], healthy: ready },
    provenance: {
      generated_at: `2026-08-10T12:00:0${ready}Z`,
      journal_revision: ready + 1,
      snapshot_id: id,
      durable_revision: ready + 1,
    },
    repositories: [],
    summary: { discovered: ready, excluded: 0, included: ready, needs_attention: 0, ready_for_update: ready },
  };
}

function readyValue(): string | null {
  const label = screen.getByText("Ready to update");
  const article = label.closest("article");
  if (article === null) throw new Error("Ready summary card is missing");
  return article.querySelector("strong")?.textContent ?? null;
}
