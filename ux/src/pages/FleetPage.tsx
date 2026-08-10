import { useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { FleetScope } from "@/api/generated/enums";
import { EmptyState } from "@/components/EmptyState";
import { ErrorBanner } from "@/components/ErrorBanner";
import { AttentionCenter } from "@/features/attention/components/AttentionCenter";
import { FirstRunOnboarding } from "@/features/locations/components/FirstRunOnboarding";
import { CurrentRunPanel } from "@/features/maintenance/components/CurrentRunPanel";
import { GuidedMaintenance } from "@/features/maintenance/components/GuidedMaintenance";
import { FleetHealthSummary } from "@/features/overview/components/FleetHealthSummary";
import type { OverviewData } from "@/features/overview/hooks/useOverviewData";
import { ExclusionNotice } from "@/features/repositories/components/ExclusionNotice";
import { RepositoryTable } from "@/features/repositories/components/RepositoryTable";
import type { ExperienceMode } from "@/preferences/storage";

interface Props {
  state: OverviewData;
  experience: ExperienceMode;
  onOpenSettings: () => void;
  onOpenHelp: () => void;
  onOpenHistory: () => void;
}

export function FleetPage({ state, experience, onOpenSettings, onOpenHelp, onOpenHistory }: Props) {
  const { t } = useTranslation();
  const repositories = state.fleet?.repositories ?? [];
  const includedIds = useMemo(() => repositories.filter((repo) => repo.scope === FleetScope.INCLUDED).map((repo) => repo.repository.repository_id), [repositories]);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const initializedSelection = useRef(false);

  useEffect(() => {
    if (!initializedSelection.current && includedIds.length > 0) {
      initializedSelection.current = true;
      setSelectedIds(includedIds);
      return;
    }
    setSelectedIds((current) => current.filter((id) => includedIds.includes(id)));
  }, [includedIds]);

  if (state.locations.length === 0 && !state.loading) {
    return <main className="page page--narrow"><FirstRunOnboarding locations={state.locations} actionsDisabled={state.activeRun !== null} onChanged={state.locationsChanged} onHelp={onOpenHelp} /></main>;
  }

  return <main className="page">
    <header className="page-heading"><div><span className="eyebrow">{t("fleetHome.eyebrow")}</span><h1>{t("fleetHome.title")}</h1><p>{t("fleetHome.subtitle")}</p></div></header>
    {state.error ? <ErrorBanner message={state.error} /> : null}
    <FleetHealthSummary summary={state.fleet?.summary ?? null} selectedCount={selectedIds.length} />

    {repositories.length > 0 ? <GuidedMaintenance
      repositories={repositories}
      selectedIds={selectedIds}
      activeRun={state.activeRun}
      reviewPreparation={state.fleet?.review_preparation ?? null}
      onRun={(action, options) => void state.runFleet(action, options)}
      onShowIssues={() => document.getElementById("attention-center")?.scrollIntoView({ behavior: "smooth", block: "start" })}
      onAddRepositories={onOpenSettings}
    /> : null}

    <CurrentRunPanel run={state.activeRun} detail={state.recentRunDetail} onCancel={() => void state.cancelFleet()} onInspect={() => { const runId = state.recentRunDetail?.run.fleet_run_id; if (runId) void state.selectRun(runId); onOpenHistory(); }} />

    {state.fleet?.attention && (state.fleet.attention.groups ?? []).length > 0 ? <AttentionCenter
      attention={state.fleet.attention}
      actionsDisabled={state.activeRun !== null}
      onRun={(action, repositoryIds) => void state.runFleet(action, { repositoryIds })}
      onHelp={onOpenHelp}
    /> : null}

    <ExclusionNotice excluded={state.fleet?.summary?.excluded ?? 0} />
    <section className="panel repository-panel">
      <div className="section-heading"><div><span className="eyebrow">{t("fleet.eyebrow")}</span><h2>{t("fleet.title")}</h2><p>{t("fleetHome.repositoryHint")}</p></div></div>
      {state.loading ? <p>{t("fleet.loading")}</p> : null}
      {!state.loading && repositories.length === 0 ? <EmptyState title={t("fleet.emptyTitle")} message={t("fleet.emptyMessage")} /> : null}
      {repositories.length > 0 ? <RepositoryTable repositories={repositories} selectedIds={selectedIds} onSelectionChange={setSelectedIds} actionsDisabled={state.activeRun !== null} advanced={experience === "advanced"} onSetExcluded={(repo, excluded) => void state.setExcluded(repo, excluded)} /> : null}
    </section>
  </main>;
}
