import { useTranslation } from "react-i18next";

import { OperationAction } from "@/domain/api/generated/enums";
import type { FleetSnapshot } from "@/domain/api/models";

interface SnapshotProvenanceProps {
  fleet: FleetSnapshot | null;
}

function shortId(value: string | null | undefined): string {
  if (!value) return "—";
  return value.length > 24 ? `${value.slice(0, 20)}…` : value;
}

export function SnapshotProvenance({ fleet }: SnapshotProvenanceProps) {
  const { i18n, t } = useTranslation();
  if (!fleet) return null;

  const provenance = fleet.provenance;
  const generatedAt = new Intl.DateTimeFormat(i18n.language, {
    dateStyle: "medium",
    timeStyle: "medium",
  }).format(new Date(provenance.generated_at));
  const latest = provenance.latest_fleet_run_ids ?? {};

  return (
    <section className="panel provenance-strip" aria-label={t("provenance.ariaLabel")}>
      <div>
        <span className="eyebrow">{t("provenance.title")}</span>
        <p>{t("provenance.description")}</p>
      </div>
      <dl className="provenance-grid">
        <div><dt>{t("provenance.snapshot")}</dt><dd><code title={provenance.snapshot_id}>{shortId(provenance.snapshot_id)}</code></dd></div>
        <div><dt>{t("provenance.durableRevision")}</dt><dd><code>{provenance.durable_revision}</code></dd></div>
        <div><dt>{t("provenance.journalRevision")}</dt><dd><code>{provenance.journal_revision}</code></dd></div>
        <div><dt>{t("provenance.generated")}</dt><dd>{generatedAt}</dd></div>
        <div><dt>{t("provenance.initRun")}</dt><dd><code>{shortId(latest[OperationAction.INIT])}</code></dd></div>
        <div><dt>{t("provenance.planRun")}</dt><dd><code>{shortId(latest[OperationAction.PLAN])}</code></dd></div>
        <div><dt>{t("provenance.updateRun")}</dt><dd><code>{shortId(latest[OperationAction.UPDATE])}</code></dd></div>
        <div><dt>{t("provenance.verifyRun")}</dt><dd><code>{shortId(latest[OperationAction.VERIFY])}</code></dd></div>
        <div>
          <dt>{t("provenance.policies")}</dt>
          <dd title={(provenance.policy_ids ?? []).join("\n")}>{provenance.policy_ids?.length ?? 0}</dd>
        </div>
      </dl>
    </section>
  );
}
