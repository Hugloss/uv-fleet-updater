import { useTranslation } from "react-i18next";

import { Verdict as VerdictValue } from "@/api/generated/enums";
import type { OperationReport } from "@/api/models";
import { StatusBadge } from "@/components/StatusBadge";
import { verdictLabel, verdictTone } from "@/features/operations/presentation";
import { explanationCopy } from "@/features/repositories/explanations";

interface OperationResultCardProps {
  report: OperationReport;
}

function technical(value: string | null | undefined): string {
  return value?.replaceAll("_", " ").toLowerCase() ?? "—";
}

export function OperationResultCard({ report }: OperationResultCardProps) {
  const { t } = useTranslation();
  const explanation = explanationCopy(t, report.reason_code);
  const changes = report.dependencies?.changes ?? [];
  const validation = report.validation;
  const git = report.git;
  const unexpectedFiles = git?.unexpected_files ?? [];
  const verdict = report.repository_verdict ?? VerdictValue.UNKNOWN;

  return (
    <article className="operation-result-card">
      <div className="operation-result-heading">
        <div>
          <strong>{report.repository.name}</strong>
          <small>{report.repository.path}</small>
        </div>
        <StatusBadge
          label={verdictLabel(t, verdict)}
          tone={verdictTone(verdict)}
        />
      </div>

      <div className="operation-result-explanation issue-guidance">
        <div><span>{t("attention.whatHappened")}</span><p>{explanation.what}</p></div>
        <div><span>{t("attention.whatItMeans")}</span><p>{explanation.impact}</p></div>
        <div><span>{t("attention.whatToDo")}</span><p>{explanation.nextAction}</p></div>
      </div>

      {report.diagnostic ? (
        <div className="history-alert">
          <strong>{t("history.diagnostic")}: {technical(report.diagnostic.code)}</strong>
          <span>{report.diagnostic.detail}</span>
        </div>
      ) : null}

      {report.recipe ? (
        <details className="history-details">
          <summary>{t("history.commandOutput")}: {report.recipe.recipe}</summary>
          <dl className="technical-grid">
            <div><dt>{t("history.command")}</dt><dd>{report.recipe.argv.join(" ")}</dd></div>
            <div><dt>{t("history.exitCode")}</dt><dd>{report.recipe.exit_code}</dd></div>
            {report.recipe.sbom_component_count !== null && report.recipe.sbom_component_count !== undefined ? <div><dt>{t("history.sbomComponents")}</dt><dd>{report.recipe.sbom_component_count}</dd></div> : null}
          </dl>
          {report.recipe.output ? <pre className="command-output">{report.recipe.output}</pre> : null}
        </details>
      ) : null}

      {report.migration ? (
        <details className="history-details" open>
          <summary>{t("history.migrationResult")}</summary>
          <dl className="technical-grid">
            <div><dt>{t("history.migrationSource")}</dt><dd>{report.migration.source}</dd></div>
            <div><dt>{t("history.branch")}</dt><dd>{report.migration.branch ?? "—"}</dd></div>
            <div><dt>{t("history.commit")}</dt><dd>{report.migration.commit ?? "—"}</dd></div>
          </dl>
          {(report.migration.changed_files ?? []).length ? <div className="history-file-list"><strong>{t("history.changedFiles")}</strong><ul>{(report.migration.changed_files ?? []).map((file) => <li key={file}>{file}</li>)}</ul></div> : null}
        </details>
      ) : null}

      {report.dependencies ? (
        <div className="operation-metrics">
          <span>{t("history.packagesChanged", { count: report.dependencies.packages_changed ?? 0 })}</span>
          <span>{t("history.directChanged", { count: report.dependencies.direct_changed ?? 0 })}</span>
          <span>{t("history.transitiveChanged", { count: report.dependencies.transitive_changed ?? 0 })}</span>
        </div>
      ) : null}

      {changes.length > 0 ? (
        <details className="history-details">
          <summary>{t("history.dependencyChanges", { count: changes.length })}</summary>
          <div className="table-shell history-change-table">
            <table>
              <thead>
                <tr>
                  <th>{t("history.package")}</th>
                  <th>{t("history.kind")}</th>
                  <th>{t("history.before")}</th>
                  <th>{t("history.after")}</th>
                  <th>{t("history.change")}</th>
                </tr>
              </thead>
              <tbody>
                {changes.map((change) => (
                  <tr key={`${change.name}-${change.before ?? ""}-${change.after ?? ""}`}>
                    <td><strong>{change.name}</strong></td>
                    <td>{technical(change.dependency_kind)}</td>
                    <td>{change.before ?? "—"}</td>
                    <td>{change.after ?? "—"}</td>
                    <td>{change.changes.map(technical).join(", ")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      ) : null}

      <details className="history-details">
        <summary>{t("history.technicalDetails")}</summary>
        <dl className="technical-grid">
          <div><dt>{t("history.operationId")}</dt><dd>{report.provenance.operation_id}</dd></div>
          <div><dt>{t("history.reasonCode")}</dt><dd>{report.reason_code}</dd></div>
          <div><dt>{t("history.execution")}</dt><dd>{technical(report.execution_status)}</dd></div>
          <div><dt>{t("history.policy")}</dt><dd>{report.provenance.policy_id ?? "—"}</dd></div>
          {git ? <>
            <div><dt>{t("history.branch")}</dt><dd>{git.branch ?? technical(git.branch_state)}</dd></div>
            <div><dt>{t("history.gitFinal")}</dt><dd>{technical(git.final_state)}</dd></div>
          </> : null}
          {validation ? <>
            <div><dt>{t("history.tests")}</dt><dd>{technical(validation.tests)}</dd></div>
            <div><dt>{t("history.audit")}</dt><dd>{technical(validation.security_audit)}</dd></div>
            <div><dt>{t("history.lockfile")}</dt><dd>{technical(validation.lockfile)}</dd></div>
            <div><dt>{t("history.environment")}</dt><dd>{technical(validation.environment)}</dd></div>
          </> : null}
        </dl>
        {unexpectedFiles.length ? (
          <div className="history-file-list">
            <strong>{t("history.unexpectedFiles")}</strong>
            <ul>{unexpectedFiles.map((file) => <li key={file}>{file}</li>)}</ul>
          </div>
        ) : null}
      </details>
    </article>
  );
}
