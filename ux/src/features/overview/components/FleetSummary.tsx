import { useTranslation } from "react-i18next";

import type { FleetSummary as FleetSummaryModel } from "@/api/models";
import { SummaryCard } from "@/components/SummaryCard";

interface FleetSummaryProps {
  summary: FleetSummaryModel | null;
}

export function FleetSummary({ summary }: FleetSummaryProps) {
  const { t } = useTranslation();

  return (
    <section className="summary-grid" aria-label={t("summary.ariaLabel")}>
      <SummaryCard
        label={t("summary.repositories")}
        value={summary?.discovered ?? 0}
        hint={t("summary.repositoriesHint")}
      />
      <SummaryCard
        label={t("summary.ready")}
        value={summary?.ready_for_update ?? 0}
        hint={t("summary.readyHint")}
      />
      <SummaryCard
        label={t("summary.stale")}
        value={summary?.stale ?? 0}
        hint={t("summary.staleHint")}
      />
      <SummaryCard
        label={t("summary.notChecked")}
        value={summary?.not_checked ?? 0}
        hint={t("summary.notCheckedHint")}
      />
      <SummaryCard
        label={t("summary.attention")}
        value={summary?.needs_attention ?? 0}
        hint={t("summary.attentionHint")}
      />
      <SummaryCard
        label={t("summary.excluded")}
        value={summary?.excluded ?? 0}
        hint={t("summary.excludedHint")}
      />
    </section>
  );
}
