import type { SupportedLanguage } from "@/i18n/resources";

const LANGUAGE_KEY = "uv-fleet.language";

export function loadLanguagePreference(): SupportedLanguage | null {
  const value = window.localStorage.getItem(LANGUAGE_KEY);
  return value === "en" || value === "sv" ? value : null;
}

export function saveLanguagePreference(language: SupportedLanguage): void {
  window.localStorage.setItem(LANGUAGE_KEY, language);
}
