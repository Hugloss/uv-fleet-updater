import { useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { CommandSafety, OperationAction, OperationTargetKind, WorkflowExecutionStatus, WorkflowHealthChange } from "@/api/generated/enums";
import type { FleetCommandCenter, WorkflowCatalog, WorkflowCreate, WorkflowDefinition } from "@/api/models";
import { StatusBadge } from "@/components/StatusBadge";

interface Props {
  catalog: WorkflowCatalog | null;
  commands: FleetCommandCenter | null;
  actionsDisabled: boolean;
  onCreate: (workflow: WorkflowCreate) => void;
  onUpdate: (workflowId: string, workflow: WorkflowCreate) => void;
  onDelete: (workflowId: string) => void;
  onRun: (workflowId: string) => void;
}

function editable(definition: WorkflowDefinition): WorkflowCreate {
  return { name: definition.name, enabled: definition.enabled ?? false, interval_minutes: definition.interval_minutes ?? null, run_on_start: definition.run_on_start ?? false, stop_on_attention: definition.stop_on_attention ?? true, steps: definition.steps };
}

export function WorkflowCenter({ catalog, commands, actionsDisabled, onCreate, onUpdate, onDelete, onRun }: Props) {
  const { t } = useTranslation();
  const recipes = (commands?.recipes ?? []).filter((row) => row.spec.safety === CommandSafety.READ_ONLY);
  const [name, setName] = useState("Daily health");
  const [interval, setInterval] = useState(1440);
  const [runOnStart, setRunOnStart] = useState(false);
  const [selected, setSelected] = useState<string[]>([]);
  const [notificationPermission, setNotificationPermission] = useState<NotificationPermission | "unsupported">(
    () => typeof Notification === "undefined" ? "unsupported" : Notification.permission,
  );
  const notifiedExecutions = useRef(new Map<string, string>());
  const notificationBaseline = useRef(false);
  const selectedSet = useMemo(() => new Set(selected), [selected]);

  useEffect(() => {
    if (!catalog) return;
    const next = new Map<string, string>();
    for (const item of catalog.workflows ?? []) {
      const execution = item.latest_execution;
      if (!execution?.finished_at || !item.health_change) continue;
      const key = `${execution.workflow_run_id}:${item.health_change}`;
      next.set(item.definition.workflow_id, key);
      if (
        notificationBaseline.current &&
        notificationPermission === "granted" &&
        notifiedExecutions.current.get(item.definition.workflow_id) !== key &&
        (item.health_change === WorkflowHealthChange.NEW_ISSUES || item.health_change === WorkflowHealthChange.RESOLVED)
      ) {
        new Notification(t("workflows.notificationTitle"), {
          body: t("workflows.notificationBody", { name: item.definition.name, change: t(`workflows.health.${item.health_change}`) }),
        });
      }
    }
    notifiedExecutions.current = next;
    notificationBaseline.current = true;
  }, [catalog, notificationPermission, t]);

  const enableNotifications = async () => {
    if (typeof Notification === "undefined") return;
    setNotificationPermission(await Notification.requestPermission());
  };
  const save = () => {
    const chosen = recipes.filter((row) => selectedSet.has(row.spec.recipe));
    if (!name.trim() || chosen.length === 0) return;
    onCreate({ name: name.trim(), enabled: false, interval_minutes: interval, run_on_start: runOnStart, stop_on_attention: false, steps: chosen.map((row) => ({ action: OperationAction.RECIPE, target: { kind: OperationTargetKind.RECIPE, recipe: row.spec.recipe, task: null, args: [] }, repository_ids: null })) });
  };
  return <section className="panel workflow-panel" aria-label={t("workflows.title")}>
    <div className="section-heading"><div><span className="eyebrow">{t("workflows.eyebrow")}</span><h2>{t("workflows.title")}</h2><p>{t("workflows.description")}</p></div></div>
    <div className="workflow-builder"><input value={name} onChange={(event) => setName(event.target.value)} /><input type="number" min={1} max={10080} value={interval} onChange={(event) => setInterval(Number(event.target.value))} /><span>{t("workflows.minutes")}</span><label className="inline-check"><input type="checkbox" checked={runOnStart} onChange={(event) => setRunOnStart(event.target.checked)} />{t("workflows.runOnStart")}</label>{notificationPermission === "default" ? <button className="button button--secondary" type="button" onClick={enableNotifications}>{t("workflows.enableNotifications")}</button> : null}</div>
    <div className="workflow-recipes">{recipes.map((row) => <label className="inline-check" key={row.spec.recipe}><input type="checkbox" checked={selectedSet.has(row.spec.recipe)} onChange={(event) => setSelected((current) => event.target.checked ? [...current, row.spec.recipe] : current.filter((item) => item !== row.spec.recipe))} />{row.spec.label}</label>)}</div>
    <button className="button button--secondary" type="button" disabled={selected.length === 0} onClick={save}>{t("workflows.save")}</button>
    <div className="workflow-list">{(catalog?.workflows ?? []).map((item) => {
      const latest = item.latest_execution;
      const status = latest?.status ?? null;
      return <article className="recipe-card" key={item.definition.workflow_id}><div className="recipe-card-heading"><div><strong>{item.definition.name}</strong><small>{t("workflows.steps", { count: item.definition.steps.length, minutes: item.definition.interval_minutes ?? "—" })}</small></div>{status ? <StatusBadge label={status} tone={status === WorkflowExecutionStatus.COMPLETED ? "success" : status === WorkflowExecutionStatus.RUNNING ? "info" : "warning"} /> : null}</div>
        {item.health_change && item.health_change !== WorkflowHealthChange.UNCHANGED ? <StatusBadge label={t(`workflows.health.${item.health_change}`)} tone={item.health_change === WorkflowHealthChange.RESOLVED ? "success" : item.health_change === WorkflowHealthChange.FIRST_RUN ? "neutral" : "warning"} /> : null}
        <div className="campaign-actions"><button className="button button--primary" type="button" disabled={actionsDisabled || status === WorkflowExecutionStatus.RUNNING} onClick={() => onRun(item.definition.workflow_id)}>{t("workflows.run")}</button><button className="button button--secondary" type="button" disabled={actionsDisabled} onClick={() => onUpdate(item.definition.workflow_id, { ...editable(item.definition), enabled: !item.definition.enabled })}>{item.definition.enabled ? t("workflows.disable") : t("workflows.enable")}</button><button className="button button--secondary" type="button" disabled={actionsDisabled} onClick={() => onDelete(item.definition.workflow_id)}>{t("common.remove")}</button></div>
      </article>;
    })}</div>
  </section>;
}
