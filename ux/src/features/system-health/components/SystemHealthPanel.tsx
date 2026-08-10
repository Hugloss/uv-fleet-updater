import type { TFunction } from "i18next";
import { useTranslation } from "react-i18next";

import { SystemHealthStatus, ToolHealthReason, ToolStatus as ToolStatusValue } from "@/domain/api/generated/enums";
import type { SystemHealth, ToolHealth, ToolStatus } from "@/domain/api/models";
import { StatusBadge } from "@/components/common/StatusBadge";

interface SystemHealthPanelProps {
  health: SystemHealth | null;
}

function statusLabel(t: TFunction, status: ToolStatus): string {
  switch (status) {
    case ToolStatusValue.READY: return t("systemHealth.status.READY");
    case ToolStatusValue.MISSING: return t("systemHealth.status.MISSING");
    case ToolStatusValue.VERSION_UNSUPPORTED: return t("systemHealth.status.VERSION_UNSUPPORTED");
    case ToolStatusValue.BROKEN: return t("systemHealth.status.BROKEN");
    case ToolStatusValue.OPTIONAL_MISSING: return t("systemHealth.status.OPTIONAL_MISSING");
  }
}

function reasonLabel(t: TFunction, tool: ToolHealth): string {
  switch (tool.reason_code) {
    case ToolHealthReason.TOOL_MISSING: return t("systemHealth.reason.TOOL_MISSING", { tool: tool.name });
    case ToolHealthReason.OPTIONAL_TOOL_MISSING: return t("systemHealth.reason.OPTIONAL_TOOL_MISSING", { tool: tool.name });
    case ToolHealthReason.TOOL_BROKEN: return t("systemHealth.reason.TOOL_BROKEN", { tool: tool.name });
    case ToolHealthReason.UV_VERSION_UNSUPPORTED: return t("systemHealth.reason.UV_VERSION_UNSUPPORTED");
    default: return tool.version ?? t("systemHealth.reason.NONE");
  }
}

export function SystemHealthPanel({ health }: SystemHealthPanelProps) {
  const { t } = useTranslation();
  if (health === null || health.status === SystemHealthStatus.READY) return null;

  return (
    <section className="notice notice--warning" aria-labelledby="system-health-title">
      <div>
        <h2 id="system-health-title">{t("systemHealth.title")}</h2>
        <p>{t("systemHealth.description")}</p>
      </div>
      <div className="tool-list">
        {health.tools.map((tool) => (
          <div className="tool-row" key={tool.name}>
            <strong>{tool.name}</strong>
            <StatusBadge
              label={statusLabel(t, tool.status)}
              tone={tool.status === ToolStatusValue.READY ? "success" : tool.required ? "danger" : "warning"}
            />
            <span>{reasonLabel(t, tool)}</span>
            {tool.detail ? <details><summary>{t("systemHealth.technicalDetail")}</summary><code>{tool.detail}</code></details> : null}
          </div>
        ))}
      </div>
    </section>
  );
}
