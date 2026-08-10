import { defineConfig } from "i18next-cli";

export default defineConfig({
  locales: ["en", "sv"],
  extract: {
    input: ["src/**/*.{ts,tsx}"],
    ignore: ["src/**/*.test.{ts,tsx}", "src/api/generated/**", "src/i18n/**"],
    output: "src/i18n/locales/{{language}}/{{namespace}}.json",
    primaryLanguage: "en",
    secondaryLanguages: ["sv"],
    sort: true,
  },
  lint: {
    checkConcatenation: "error",
    checkInterpolationParams: true,
  },
});
