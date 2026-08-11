import { useCallback, useEffect, useState } from "react";

export type AppPage = "fleet" | "history" | "recovery" | "tools" | "settings" | "help";

const PAGES = new Set<AppPage>(["fleet", "history", "recovery", "tools", "settings", "help"]);

function pageFromHash(): AppPage {
  const value = window.location.hash.replace(/^#\/?/, "").split("?")[0];
  return PAGES.has(value as AppPage) ? value as AppPage : "fleet";
}

export interface AppNavigationState {
  page: AppPage;
  navigate(page: AppPage): void;
}

export function useAppNavigation(): AppNavigationState {
  const [page, setPageState] = useState<AppPage>(() => pageFromHash());

  useEffect(() => {
    const onHashChange = () => setPageState(pageFromHash());
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  const navigate = useCallback((next: AppPage) => {
    window.location.hash = next === "fleet" ? "#fleet" : `#${next}`;
    setPageState(next);
  }, []);

  return { page, navigate };
}
