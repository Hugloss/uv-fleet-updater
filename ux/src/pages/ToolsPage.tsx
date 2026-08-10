import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { OperationAction, OperationTargetKind, UvRecipeId } from "@/api/generated/enums";
import { DependencyCampaign } from "@/features/campaigns/components/DependencyCampaign";
import { DependencyGroupCampaign } from "@/features/campaigns/components/DependencyGroupCampaign";
import { PythonCampaign } from "@/features/campaigns/components/PythonCampaign";
import { FleetCommandCenter } from "@/features/commands/components/FleetCommandCenter";
import { AdoptUv } from "@/features/migration/components/AdoptUv";
import type { OverviewData } from "@/features/overview/hooks/useOverviewData";
import { SecurityCenter } from "@/features/security/components/SecurityCenter";
import { WorkflowCenter } from "@/features/workflows/components/WorkflowCenter";
import type { ExperienceMode } from "@/preferences/storage";

type ToolId = "dependency" | "security" | "workflows" | "python" | "groups" | "commands" | "migration";
const STANDARD_TOOLS: ToolId[] = ["dependency", "security", "workflows"];
const ADVANCED_TOOLS: ToolId[] = ["python", "groups", "commands", "migration"];

export function ToolsPage({ state, experience, onOpenSettings }: { state: OverviewData; experience: ExperienceMode; onOpenSettings: () => void }) {
  const { t } = useTranslation();
  const allowed = experience === "advanced" ? [...STANDARD_TOOLS, ...ADVANCED_TOOLS] : STANDARD_TOOLS;
  const [selected, setSelected] = useState<ToolId | null>(null);
  const disabled = state.activeRun !== null;
  useEffect(() => { void state.refreshProductViews().catch(() => undefined); }, [state.refreshProductViews]);
  return <main className="page"><header className="page-heading"><div><span className="eyebrow">{t("tools.eyebrow")}</span><h1>{t("tools.title")}</h1><p>{t("tools.description")}</p></div></header>
    {!selected ? <section className="tool-picker">{allowed.map((tool) => <button className="tool-picker-card" type="button" key={tool} onClick={() => setSelected(tool)}><strong>{t(`tools.items.${tool}.title`)}</strong><span>{t(`tools.items.${tool}.description`)}</span><small>{t("tools.open")}</small></button>)}{experience === "standard" ? <button className="tool-picker-card tool-picker-card--advanced" type="button" onClick={onOpenSettings}><strong>{t("tools.advancedTitle")}</strong><span>{t("tools.advancedMessage")}</span><small>{t("tools.enableAdvanced")}</small></button> : null}</section> : <><button className="text-button tool-back" type="button" onClick={() => setSelected(null)}>← {t("tools.back")}</button>{selected === "dependency" ? <DependencyCampaign preview={state.campaign} loading={state.campaignLoading} actionsDisabled={disabled} onPreview={(name) => void state.previewCampaign(name)} onRun={(action, target, repositoryIds) => void state.runFleet(action, { target, repositoryIds })} /> : null}{selected === "security" ? <SecurityCenter security={state.security} actionsDisabled={disabled} onRunRecipe={(target) => void state.runFleet(OperationAction.RECIPE, { target })} onPlanRemediation={(packageName, repositoryIds) => void state.runFleet(OperationAction.PLAN, { target: { kind: OperationTargetKind.DEPENDENCY, package: packageName }, repositoryIds })} sbomRunId={state.commandCenter?.recipes.find((row) => row.spec.recipe === UvRecipeId.SBOM)?.latest_run_id ?? null} /> : null}{selected === "workflows" ? <WorkflowCenter catalog={state.workflows} commands={state.commandCenter} actionsDisabled={disabled} onCreate={(workflow) => void state.createWorkflow(workflow)} onUpdate={(id, workflow) => void state.updateWorkflow(id, workflow)} onDelete={(id) => void state.deleteWorkflow(id)} onRun={(id) => void state.runWorkflow(id)} /> : null}{selected === "python" ? <PythonCampaign preview={state.pythonCampaign} loading={state.pythonCampaignLoading} actionsDisabled={disabled} onPreview={(version, minimum) => void state.previewPythonCampaign(version, minimum)} onRun={(action, target, repositoryIds) => void state.runFleet(action, { target, repositoryIds })} /> : null}{selected === "groups" ? <DependencyGroupCampaign preview={state.groupCampaign} loading={state.groupCampaignLoading} actionsDisabled={disabled} onPreview={(group) => void state.previewGroupCampaign(group)} onRun={(action, target, repositoryIds) => void state.runFleet(action, { target, repositoryIds })} /> : null}{selected === "commands" ? <FleetCommandCenter center={state.commandCenter} actionsDisabled={disabled} onRun={(target, repositoryIds) => void state.runFleet(OperationAction.RECIPE, repositoryIds === undefined ? { target } : { target, repositoryIds })} /> : null}{selected === "migration" ? <AdoptUv preview={state.adoptUv} actionsDisabled={disabled} onRun={(action, target, repositoryIds) => void state.runFleet(action, { target, repositoryIds })} /> : null}</>}
  </main>;
}
