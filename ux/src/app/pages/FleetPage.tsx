import { useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { useMutationBusy, useMutationIdentity } from "@/app/ApiClientProvider";
import { useFleetRunActions, useFleetRunRevision, useFleetRunStatus } from "@/app/FleetRunProvider";
import type { ExperienceMode } from "@/app/preferences";
import { ReadStateNotice } from "@/app/reads/ReadStateNotice";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorBanner } from "@/components/common/ErrorBanner";
import { PageHeading } from "@/components/common/PageHeading";
import { FleetScope } from "@/domain/api/generated/enums";
import { AttentionCenter } from "@/features/attention/AttentionFeature";
import { useFleetSnapshot } from "@/features/fleet/FleetFeature";
import { FirstRunOnboarding, useLocations } from "@/features/locations/LocationsFeature";
import { CurrentRunPanel, GuidedMaintenance } from "@/features/maintenance/MaintenanceFeature";
import { FleetHealthSummary } from "@/features/overview/OverviewFeature";
import { ExclusionNotice, RepositoryTable, useRepositoryExclusion } from "@/features/repositories/RepositoriesFeature";

interface Props {
  experience: ExperienceMode;
  refreshToken: number;
  onOpenSettings: () => void;
  onOpenHelp: () => void;
  onOpenHistory: () => void;
}

export function FleetPage({ experience, refreshToken, onOpenSettings, onOpenHelp, onOpenHistory }: Props) {
  const { t } = useTranslation();
  const runStatus = useFleetRunStatus();
  const runActions = useFleetRunActions();
  const runRevision = useFleetRunRevision();
  const mutationBusy = useMutationBusy();
  const fleet = useFleetSnapshot(refreshToken + runRevision);
  const locations = useLocations(refreshToken);
  const exclusion = useRepositoryExclusion();
  const snapshot = fleet.resource.data;
  const locationValues = locations.resource.data?.locations ?? [];
  const repositories = snapshot?.repositories ?? [];
  const includedIds = useMemo(
    () => repositories.filter((repo) => repo.scope === FleetScope.INCLUDED).map((repo) => repo.repository.repository_id),
    [repositories],
  );
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  useMutationIdentity("fleet-run", `selection:${[...selectedIds].sort().join(",")}`);
  const initializedSelection = useRef(false);
  const actionsDisabled = runStatus.activeRun !== null || mutationBusy;
  const blockingError = fleet.resource.status === "read-error"
    ? fleet.resource.failure?.message ?? null
    : locations.resource.status === "read-error"
      ? locations.resource.failure?.message ?? null
      : runStatus.error;

  useEffect(() => {
    if (!initializedSelection.current && includedIds.length > 0) {
      initializedSelection.current = true;
      setSelectedIds(includedIds);
      return;
    }
    setSelectedIds((current) => current.filter((id) => includedIds.includes(id)));
  }, [includedIds]);

  if (locationValues.length === 0 && locations.resource.status !== "read-loading") {
    return (
      <main className="page page--narrow">
        <FirstRunOnboarding locations={locationValues} actionsDisabled={actionsDisabled} onHelp={onOpenHelp} />
      </main>
    );
  }

  return <main className="page">
    <PageHeading eyebrow={t("fleetHome.eyebrow")} title={t("fleetHome.title")} description={t("fleetHome.subtitle")} />
    {blockingError ? <ErrorBanner message={blockingError} /> : null}
    <ReadStateNotice resource={fleet.resource} onRefresh={() => void fleet.refresh()} />
    <FleetHealthSummary summary={snapshot?.summary ?? null} selectedCount={selectedIds.length} />
    {repositories.length > 0 ? <GuidedMaintenance
      repositories={repositories}
      selectedIds={selectedIds}
      activeRun={runStatus.activeRun}
      reviewPreparation={snapshot?.review_preparation ?? null}
      onRun={(action, options) => void runActions.runFleet(action, options)}
      onShowIssues={() => document.getElementById("attention-center")?.scrollIntoView({ behavior: "smooth", block: "start" })}
      onAddRepositories={onOpenSettings}
    /> : null}
    <CurrentRunPanel run={runStatus.activeRun} detail={runStatus.recentRunDetail} onCancel={() => void runActions.cancelFleet()} onInspect={onOpenHistory} />
    {snapshot?.attention && (snapshot.attention.groups ?? []).length > 0 ? <AttentionCenter
      attention={snapshot.attention}
      actionsDisabled={actionsDisabled}
      onRun={(action, repositoryIds) => void runActions.runFleet(action, { repositoryIds })}
      onHelp={onOpenHelp}
    /> : null}
    <ExclusionNotice excluded={snapshot?.summary?.excluded ?? 0} />
    <section className="panel repository-panel">
      <div className="section-heading"><div><span className="eyebrow">{t("fleet.eyebrow")}</span><h2>{t("fleet.title")}</h2><p>{t("fleetHome.repositoryHint")}</p></div></div>
      {fleet.resource.status === "read-loading" ? <p>{t("fleet.loading")}</p> : null}
      {fleet.resource.status !== "read-loading" && repositories.length === 0 ? <EmptyState title={t("fleet.emptyTitle")} message={t("fleet.emptyMessage")} /> : null}
      {repositories.length > 0 ? <RepositoryTable repositories={repositories} selectedIds={selectedIds} onSelectionChange={setSelectedIds} actionsDisabled={actionsDisabled} advanced={experience === "advanced"} onSetExcluded={(repo, excluded) => void exclusion.setExcluded(repo, excluded)} /> : null}
    </section>
  </main>;
}
