import { useTranslation } from "react-i18next";

import type { WriteCommandResult } from "@/domain/mutations/WriteCommandResult";
import { RecoveryPanel } from "@/components/common/RecoveryPanel";

interface MutationFeedbackProps {
  result: WriteCommandResult<unknown> | null;
  onRefresh?: () => void;
  onRetry?: () => void;
}

export function MutationFeedback({ result, onRefresh, onRetry }: MutationFeedbackProps) {
  const { t } = useTranslation();
  if (result === null || result.outcome === "saved" || result.outcome === "superseded") return null;

  if (result.outcome === "saved-refresh-required") {
    return <RecoveryPanel
      title={t("mutationFeedback.savedRefreshTitle")}
      message={t("mutationFeedback.savedRefreshMessage")}
      actions={onRefresh ? <button className="button button--secondary" type="button" onClick={onRefresh}>{t("mutationFeedback.refresh")}</button> : undefined}
    />;
  }

  if (result.outcome === "stale") {
    return <RecoveryPanel
      title={t("mutationFeedback.staleTitle")}
      message={t("mutationFeedback.staleMessage")}
      actions={onRefresh ? <button className="button button--secondary" type="button" onClick={onRefresh}>{t("mutationFeedback.reload")}</button> : undefined}
    />;
  }

  return <RecoveryPanel
    tone="danger"
    live="assertive"
    title={t("mutationFeedback.errorTitle")}
    message={t(result.recoverable ? "mutationFeedback.recoverableMessage" : "mutationFeedback.errorMessage")}
    actions={result.recoverable && onRetry ? <button className="button button--secondary" type="button" onClick={onRetry}>{t("mutationFeedback.retry")}</button> : undefined}
  />;
}
