import { useState } from "react";

import { AppShell } from "@/app/AppShell";
import { useAppNavigation } from "@/app/navigation";
import { useOverviewData } from "@/features/overview/hooks/useOverviewData";
import { FleetPage } from "@/pages/FleetPage";
import { HelpPage } from "@/pages/HelpPage";
import { HistoryPage } from "@/pages/HistoryPage";
import { SettingsPage } from "@/pages/SettingsPage";
import { ToolsPage } from "@/pages/ToolsPage";
import { loadExperienceMode, saveExperienceMode, type ExperienceMode } from "@/preferences/storage";

export function App() {
  const state = useOverviewData();
  const { page, navigate } = useAppNavigation();
  const [experience, setExperience] = useState<ExperienceMode>(() => loadExperienceMode());
  const changeExperience = (mode: ExperienceMode) => { saveExperienceMode(mode); setExperience(mode); };

  return <AppShell page={page} experience={experience} onNavigate={navigate} onRefresh={() => void state.refresh()}>
    {page === "fleet" ? <FleetPage state={state} experience={experience} onOpenSettings={() => navigate("settings")} onOpenHelp={() => navigate("help")} onOpenHistory={() => navigate("history")} /> : null}
    {page === "history" ? <HistoryPage state={state} /> : null}
    {page === "tools" ? <ToolsPage state={state} experience={experience} onOpenSettings={() => navigate("settings")} /> : null}
    {page === "settings" ? <SettingsPage state={state} experience={experience} onExperienceChange={changeExperience} /> : null}
    {page === "help" ? <HelpPage onFleet={() => navigate("fleet")} /> : null}
  </AppShell>;
}
