import { useTranslation } from "react-i18next";

import { useMutationBusy } from "@/app/ApiClientProvider";
import { ReadStateNotice } from "@/app/reads/ReadStateNotice";
import { ErrorBanner } from "@/components/common/ErrorBanner";
import { PageHeading } from "@/components/common/PageHeading";
import { RecoveryCenter, useRecoveryActions, useRecoveryStatus } from "@/features/recovery/RecoveryFeature";

export function RecoveryPage({ refreshToken }: { refreshToken: number }) {
  const { t } = useTranslation();
  const recovery = useRecoveryStatus(refreshToken);
  const actions = useRecoveryActions();
  const busy = useMutationBusy();
  const error = recovery.resource.status === "read-error" ? recovery.resource.failure?.message ?? null : null;
  return <main className="page page--recovery">
    <PageHeading eyebrow={t("recovery.eyebrow")} title={t("recovery.title")} description={t("recovery.description")} />
    {error ? <ErrorBanner message={error} /> : null}
    <ReadStateNotice resource={recovery.resource} onRefresh={() => void recovery.refresh()} />
    <RecoveryCenter
      status={recovery.resource.data}
      actionsDisabled={busy}
      onReconcile={(operationId) => void actions.reconcile(operationId)}
      onAcknowledge={(operationId) => void actions.acknowledge(operationId, t("recovery.manualInspectionNote"))}
    />
  </main>;
}
