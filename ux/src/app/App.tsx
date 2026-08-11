import { useState } from "react";

import { AppShell } from "@/app/AppShell";
import { ComponentErrorBoundary } from "@/app/errors/ComponentErrorBoundary";
import { useAppNavigation } from "@/app/navigation";
import { FleetPage } from "@/app/pages/FleetPage";
import { HelpPage } from "@/app/pages/HelpPage";
import { HistoryPage } from "@/app/pages/HistoryPage";
import { SettingsPage } from "@/app/pages/SettingsPage";
import { RecoveryPage } from "@/app/pages/RecoveryPage";
import { ToolsPage } from "@/app/pages/ToolsPage";
import { loadExperienceMode, saveExperienceMode, type ExperienceMode } from "@/app/preferences";

export function App() {
  const { page, navigate } = useAppNavigation();
  const [experience, setExperience] = useState<ExperienceMode>(() => loadExperienceMode());
  const [refreshToken, setRefreshToken] = useState(0);
  const changeExperience = (mode: ExperienceMode) => { saveExperienceMode(mode); setExperience(mode); };

  return <AppShell page={page} experience={experience} onNavigate={navigate} onRefresh={() => setRefreshToken((value) => value + 1)}>
    <ComponentErrorBoundary key={page} area={page}>
      {page === "fleet" ? <FleetPage refreshToken={refreshToken} experience={experience} onOpenSettings={() => navigate("settings")} onOpenHelp={() => navigate("help")} onOpenHistory={() => navigate("history")} /> : null}
      {page === "history" ? <HistoryPage refreshToken={refreshToken} /> : null}
      {page === "recovery" ? <RecoveryPage refreshToken={refreshToken} /> : null}
      {page === "tools" ? <ToolsPage refreshToken={refreshToken} experience={experience} onOpenSettings={() => navigate("settings")} /> : null}
      {page === "settings" ? <SettingsPage refreshToken={refreshToken} experience={experience} onExperienceChange={changeExperience} /> : null}
      {page === "help" ? <HelpPage onFleet={() => navigate("fleet")} /> : null}
    </ComponentErrorBoundary>
  </AppShell>;
}
