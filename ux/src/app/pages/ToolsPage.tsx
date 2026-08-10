import { useState } from "react";
import { useTranslation } from "react-i18next";

import { useMutationBusy, useMutationIdentity } from "@/app/ApiClientProvider";
import { useFleetRunActions, useFleetRunRevision, useFleetRunStatus } from "@/app/FleetRunProvider";
import type { ExperienceMode } from "@/app/preferences";
import { ErrorBanner } from "@/components/common/ErrorBanner";
import { PageHeading } from "@/components/common/PageHeading";
import { OperationAction, OperationTargetKind, UvRecipeId } from "@/domain/api/generated/enums";
import { DependencyCampaign, DependencyGroupCampaign, PythonCampaign, useDependencyCampaign, useDependencyGroupCampaign, usePythonCampaign } from "@/features/campaigns/CampaignsFeature";
import { FleetCommandCenter, useFleetCommands } from "@/features/commands/CommandsFeature";
import { AdoptUv, useAdoptUvPreview } from "@/features/migration/MigrationFeature";
import { SecurityCenter, useFleetSecurity } from "@/features/security/SecurityFeature";
import { WorkflowCenter, useCreateWorkflow, useDeleteWorkflow, useRunWorkflow, useUpdateWorkflow, useWorkflowCatalog } from "@/features/workflows/WorkflowsFeature";

type ToolId = "dependency" | "security" | "workflows" | "python" | "groups" | "commands" | "migration";
const STANDARD_TOOLS: ToolId[] = ["dependency", "security", "workflows"];
const ADVANCED_TOOLS: ToolId[] = ["python", "groups", "commands", "migration"];

export function ToolsPage({ experience, refreshToken, onOpenSettings }: { experience: ExperienceMode; refreshToken: number; onOpenSettings: () => void }) {
  const { t } = useTranslation();
  const [selected, setSelected] = useState<ToolId | null>(null);
  useMutationIdentity("workflows", selected === "workflows" ? "workspace:workflows" : null);
  const runRevision = useFleetRunRevision();
  const runStatus = useFleetRunStatus();
  const runActions = useFleetRunActions();
  const mutationBusy = useMutationBusy();
  const refreshKey = refreshToken + runRevision;
  const dependency = useDependencyCampaign(refreshKey);
  const python = usePythonCampaign(refreshKey);
  const groups = useDependencyGroupCampaign(refreshKey);
  const commandsEnabled = selected === "commands" || selected === "security" || selected === "workflows";
  const commands = useFleetCommands(commandsEnabled, refreshKey);
  const security = useFleetSecurity(selected === "security", refreshKey);
  const migration = useAdoptUvPreview(selected === "migration", refreshKey);
  const workflows = useWorkflowCatalog(selected === "workflows", refreshKey);
  const createWorkflow = useCreateWorkflow();
  const updateWorkflow = useUpdateWorkflow();
  const deleteWorkflow = useDeleteWorkflow();
  const runWorkflow = useRunWorkflow();
  const allowed = experience === "advanced" ? [...STANDARD_TOOLS, ...ADVANCED_TOOLS] : STANDARD_TOOLS;
  const disabled = runStatus.activeRun !== null || mutationBusy;
  const resources = [dependency.resource, python.resource, groups.resource, commands.resource, security.resource, migration.resource, workflows.resource];
  const error = resources.find((resource) => resource.status === "read-error")?.failure?.message ?? runStatus.error;

  return <main className="page"><PageHeading eyebrow={t("tools.eyebrow")} title={t("tools.title")} description={t("tools.description")} />
    {error ? <ErrorBanner message={error} /> : null}
    {!selected ? <section className="tool-picker">{allowed.map((tool) => <button className="tool-picker-card" type="button" key={tool} onClick={() => setSelected(tool)}><strong>{t(`tools.items.${tool}.title`)}</strong><span>{t(`tools.items.${tool}.description`)}</span><small>{t("tools.open")}</small></button>)}{experience === "standard" ? <button className="tool-picker-card tool-picker-card--advanced" type="button" onClick={onOpenSettings}><strong>{t("tools.advancedTitle")}</strong><span>{t("tools.advancedMessage")}</span><small>{t("tools.enableAdvanced")}</small></button> : null}</section> : <><button className="text-button tool-back" type="button" onClick={() => setSelected(null)}>← {t("tools.back")}</button>
      {selected === "dependency" ? <DependencyCampaign preview={dependency.resource.data} loading={dependency.resource.status === "read-loading" || dependency.resource.status === "read-refreshing"} actionsDisabled={disabled} onPreview={dependency.load} onRun={(action, target, repositoryIds) => void runActions.runFleet(action, { target, repositoryIds })} /> : null}
      {selected === "security" ? <SecurityCenter security={security.resource.data} actionsDisabled={disabled} onRunRecipe={(target) => void runActions.runFleet(OperationAction.RECIPE, { target })} onPlanRemediation={(packageName, repositoryIds) => void runActions.runFleet(OperationAction.PLAN, { target: { kind: OperationTargetKind.DEPENDENCY, package: packageName }, repositoryIds })} sbomRunId={commands.resource.data?.recipes.find((row) => row.spec.recipe === UvRecipeId.SBOM)?.latest_run_id ?? null} /> : null}
      {selected === "workflows" ? <WorkflowCenter catalog={workflows.resource.data} commands={commands.resource.data} actionsDisabled={disabled} onCreate={(workflow) => void createWorkflow.create(workflow)} onUpdate={(id, workflow) => void updateWorkflow.update(id, workflow)} onDelete={(id) => void deleteWorkflow.remove(id)} onRun={(id) => void runWorkflow.run(id)} /> : null}
      {selected === "python" ? <PythonCampaign preview={python.resource.data} loading={python.resource.status === "read-loading" || python.resource.status === "read-refreshing"} actionsDisabled={disabled} onPreview={python.load} onRun={(action, target, repositoryIds) => void runActions.runFleet(action, { target, repositoryIds })} /> : null}
      {selected === "groups" ? <DependencyGroupCampaign preview={groups.resource.data} loading={groups.resource.status === "read-loading" || groups.resource.status === "read-refreshing"} actionsDisabled={disabled} onPreview={groups.load} onRun={(action, target, repositoryIds) => void runActions.runFleet(action, { target, repositoryIds })} /> : null}
      {selected === "commands" ? <FleetCommandCenter center={commands.resource.data} actionsDisabled={disabled} onRun={(target, repositoryIds) => void runActions.runFleet(OperationAction.RECIPE, repositoryIds === undefined ? { target } : { target, repositoryIds })} /> : null}
      {selected === "migration" ? <AdoptUv preview={migration.resource.data} actionsDisabled={disabled} onRun={(action, target, repositoryIds) => void runActions.runFleet(action, { target, repositoryIds })} /> : null}
    </>}
  </main>;
}
