import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { ApiClientProvider } from "@/app/ApiClientProvider";
import { App } from "@/app/App";
import { AppBootstrapProvider } from "@/app/bootstrap/AppBootstrapProvider";
import { AppErrorBoundary } from "@/app/errors/AppErrorBoundary";
import { FleetRunProvider } from "@/app/FleetRunProvider";
import { applyThemeTokens } from "@/app/theme/themeTokens";
import "@/i18n/setup";
import "@/styles/reset.css";
import "@/styles/pageLayout.css";
import "@/styles/appShell.css";
import "@/styles/controls.css";
import "@/styles/feedback.css";
import "@/styles/maintenanceWorkspace.css";
import "@/styles/repositoryWorkspace.css";
import "@/styles/runHistory.css";
import "@/styles/toolsWorkspace.css";
import "@/styles/settingsWorkspace.css";
import "@/styles/helpWorkspace.css";
import "@/styles/recoveryWorkspace.css";
import "@/styles/responsive.css";
import "@/styles/accessibility.css";

const root = document.getElementById("root");
if (root === null) throw new Error("Missing #root element");

applyThemeTokens(document.documentElement);

createRoot(root).render(
  <StrictMode>
    <AppErrorBoundary>
      <ApiClientProvider>
        <AppBootstrapProvider>
          <FleetRunProvider>
            <App />
          </FleetRunProvider>
        </AppBootstrapProvider>
      </ApiClientProvider>
    </AppErrorBoundary>
  </StrictMode>,
);
