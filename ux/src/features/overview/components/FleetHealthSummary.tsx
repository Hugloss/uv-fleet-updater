import { useTranslation } from "react-i18next";

import type { FleetSummary } from "@/api/models";
import { SummaryCard } from "@/components/SummaryCard";

interface Props { summary: FleetSummary | null; selectedCount: number; }

export function FleetHealthSummary({ summary, selectedCount }: Props) {
  const { t } = useTranslation();
  return <section className="summary-grid summary-grid--compact" aria-label={t("summary.ariaLabel")}>
    <SummaryCard label={t("summary.selected")} value={selectedCount} hint={t("summary.selectedHint")} />
    <SummaryCard label={t("summary.ready")} value={summary?.ready_for_update ?? 0} hint={t("summary.readySimpleHint")} />
    <SummaryCard label={t("summary.attention")} value={summary?.needs_attention ?? 0} hint={t("summary.attentionSimpleHint")} />
  </section>;
}
