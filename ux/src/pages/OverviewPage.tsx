import { useTranslation } from "react-i18next";

import { EmptyState } from "@/components/EmptyState";
import { AttentionCenter } from "@/features/attention/components/AttentionCenter";
import { DependencyCampaign } from "@/features/campaigns/components/DependencyCampaign";
import { DependencyGroupCampaign } from "@/features/campaigns/components/DependencyGroupCampaign";
import { PythonCampaign } from "@/features/campaigns/components/PythonCampaign";
import { WorkflowCenter } from "@/features/workflows/components/WorkflowCenter";
import { FleetCommandCenter } from "@/features/commands/components/FleetCommandCenter";
import { SecurityCenter } from "@/features/security/components/SecurityCenter";
import { AdoptUv } from "@/features/migration/components/AdoptUv";
import { OperationAction, OperationTargetKind, UvRecipeId } from "@/api/generated/enums";
import { ErrorBanner } from "@/components/ErrorBanner";
import { LanguageSwitcher } from "@/components/LanguageSwitcher";
import { RunHistory } from "@/features/history/components/RunHistory";
import { LocationManager } from "@/features/locations/components/LocationManager";
import { FleetSummary } from "@/features/overview/components/FleetSummary";
import { SnapshotProvenance } from "@/features/overview/components/SnapshotProvenance";
import { useOverviewData } from "@/features/overview/hooks/useOverviewData";
import { FleetActions } from "@/features/operations/components/FleetActions";
import { PrivacyNotice } from "@/features/privacy/components/PrivacyNotice";
import { ExclusionNotice } from "@/features/repositories/components/ExclusionNotice";
import { RepositoryTable } from "@/features/repositories/components/RepositoryTable";
import { SystemHealthPanel } from "@/features/system-health/components/SystemHealthPanel";

export function OverviewPage() {
  const { t } = useTranslation();
  const state = useOverviewData();
  const repositories = state.fleet?.repositories ?? [];
  const summary = state.fleet?.summary ?? null;

  return (
    <main className="page">
      <header className="hero">
        <div>
          <span className="eyebrow">{t("app.eyebrow")}</span>
          <h1>{t("app.title")}</h1>
          <p>{t("app.subtitle")}</p>
        </div>
        <div className="hero-actions">
          <LanguageSwitcher />
          <button className="button button--secondary" type="button" onClick={() => void state.refresh()}>
            {t("app.refresh")}
          </button>
        </div>
      </header>

      <PrivacyNotice privacy={state.privacy} />
      {state.error ? <ErrorBanner message={state.error} /> : null}
      <SystemHealthPanel health={state.health} />
      <FleetSummary summary={summary} />
      <SnapshotProvenance fleet={state.fleet} />
      <AttentionCenter
        attention={state.fleet?.attention ?? null}
        actionsDisabled={state.activeRun !== null}
        onRun={(action, repositoryIds) => void state.runFleet(action, { repositoryIds })}
      />
      <DependencyCampaign
        preview={state.campaign}
        loading={state.campaignLoading}
        actionsDisabled={state.activeRun !== null}
        onPreview={(packageName) => void state.previewCampaign(packageName)}
        onRun={(action, target, repositoryIds) => void state.runFleet(action, { target, repositoryIds })}
      />
      <PythonCampaign
        preview={state.pythonCampaign}
        loading={state.pythonCampaignLoading}
        actionsDisabled={state.activeRun !== null}
        onPreview={(version, minimumSupported) => void state.previewPythonCampaign(version, minimumSupported)}
        onRun={(action, target, repositoryIds) => void state.runFleet(action, { target, repositoryIds })}
      />
      <DependencyGroupCampaign
        preview={state.groupCampaign}
        loading={state.groupCampaignLoading}
        actionsDisabled={state.activeRun !== null}
        onPreview={(group) => void state.previewGroupCampaign(group)}
        onRun={(action, target, repositoryIds) => void state.runFleet(action, { target, repositoryIds })}
      />
      <WorkflowCenter
        catalog={state.workflows}
        commands={state.commandCenter}
        actionsDisabled={state.activeRun !== null}
        onCreate={(workflow) => void state.createWorkflow(workflow)}
        onUpdate={(workflowId, workflow) => void state.updateWorkflow(workflowId, workflow)}
        onDelete={(workflowId) => void state.deleteWorkflow(workflowId)}
        onRun={(workflowId) => void state.runWorkflow(workflowId)}
      />
      <FleetCommandCenter
        center={state.commandCenter}
        actionsDisabled={state.activeRun !== null}
        onRun={(target, repositoryIds) => void state.runFleet(OperationAction.RECIPE, repositoryIds === undefined ? { target } : { target, repositoryIds })}
      />
      <SecurityCenter
        security={state.security}
        actionsDisabled={state.activeRun !== null}
        onRunRecipe={(target) => void state.runFleet(OperationAction.RECIPE, { target })}
        onPlanRemediation={(packageName, repositoryIds) => void state.runFleet(OperationAction.PLAN, { target: { kind: OperationTargetKind.DEPENDENCY, package: packageName }, repositoryIds })}
        sbomRunId={state.commandCenter?.recipes.find((row) => row.spec.recipe === UvRecipeId.SBOM)?.latest_run_id ?? null}
      />
      <AdoptUv
        preview={state.adoptUv}
        actionsDisabled={state.activeRun !== null}
        onRun={(action, target, repositoryIds) => void state.runFleet(action, { target, repositoryIds })}
      />
      <FleetActions
        summary={summary}
        activeRun={state.activeRun}
        latestRuns={state.fleet?.latest_fleet_runs ?? []}
        reviewPreparation={state.fleet?.review_preparation ?? null}
        onRun={(action, options) => void state.runFleet(action, options)}
        onCancel={() => void state.cancelFleet()}
      />
      <RunHistory
        items={state.runHistory}
        selected={state.selectedRun}
        loading={state.historyLoading}
        detailLoading={state.detailLoading}
        hasMore={state.hasMoreHistory}
        summary={summary}
        actionsDisabled={state.activeRun !== null}
        onSelect={(runId) => void state.selectRun(runId)}
        onLoadMore={() => void state.loadMoreHistory()}
        onRunAgain={(action, options) => void state.runFleet(action, options)}
      />
      <ExclusionNotice excluded={summary?.excluded ?? 0} />
      <LocationManager
        locations={state.locations}
        actionsDisabled={state.activeRun !== null}
        onChanged={(next) => void state.locationsChanged(next)}
      />

      <section className="panel">
        <div className="section-heading">
          <div><span className="eyebrow">{t("fleet.eyebrow")}</span><h2>{t("fleet.title")}</h2></div>
        </div>
        {state.loading ? <p>{t("fleet.loading")}</p> : null}
        {!state.loading && repositories.length === 0 ? (
          <EmptyState title={t("fleet.emptyTitle")} message={t("fleet.emptyMessage")} />
        ) : null}
        {repositories.length > 0 ? (
          <RepositoryTable
            repositories={repositories}
            actionsDisabled={state.activeRun !== null}
            onSetExcluded={(repo, excluded) => void state.setExcluded(repo, excluded)}
          />
        ) : null}
      </section>
    </main>
  );
}
