import type { FleetRunHistoryPage, FleetSnapshot } from "@/domain/api/models";

export function fleetSnapshotRevision(snapshot: FleetSnapshot): string {
  const provenance = snapshot.provenance;
  return `snapshot:${provenance.snapshot_id}:state:${provenance.durable_revision}:journal:${provenance.journal_revision}`;
}

export function historyPageRevision(page: FleetRunHistoryPage): string {
  return `journal:${page.journal_revision}`;
}

export function contentRevision(value: unknown): string {
  const serialized = stableSerialize(value);
  let hash = 2166136261;
  for (let index = 0; index < serialized.length; index += 1) {
    hash ^= serialized.charCodeAt(index);
    hash = Math.imul(hash, 16777619);
  }
  return `content:${(hash >>> 0).toString(16).padStart(8, "0")}`;
}

function stableSerialize(value: unknown): string {
  if (value === null || typeof value !== "object") return JSON.stringify(value) ?? "undefined";
  if (Array.isArray(value)) return `[${value.map(stableSerialize).join(",")}]`;
  const record = value as Record<string, unknown>;
  const entries = Object.keys(record).sort().map((key) => `${JSON.stringify(key)}:${stableSerialize(record[key])}`);
  return `{${entries.join(",")}}`;
}
