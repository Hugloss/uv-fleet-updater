import js from "@eslint/js";
import { defineConfig } from "eslint/config";
import jsxA11y from "eslint-plugin-jsx-a11y";
import reactHooks from "eslint-plugin-react-hooks";
import globals from "globals";
import tseslint from "typescript-eslint";

const productionGuardrails = {
  "max-lines": ["error", { max: 600, skipBlankLines: true, skipComments: true }],
  "max-lines-per-function": [
    "error",
    { max: 80, skipBlankLines: true, skipComments: true, IIFEs: true },
  ],
  complexity: ["error", 12],
  "max-depth": ["error", 4],
  "max-params": ["error", 5],
  "max-statements": ["error", 40],
};

const typedRules = {
  "@typescript-eslint/consistent-type-imports": ["error", { prefer: "type-imports" }],
  "@typescript-eslint/no-explicit-any": "error",
  "@typescript-eslint/no-floating-promises": "error",
  "@typescript-eslint/no-misused-promises": "error",
  "@typescript-eslint/no-unnecessary-condition": "error",
  "@typescript-eslint/only-throw-error": "error",
  "@typescript-eslint/switch-exhaustiveness-check": "error",
};

const localOnlyGlobals = [
  { name: "localStorage", message: "UV Fleet is session-only; browser persistence is forbidden." },
  { name: "sessionStorage", message: "UV Fleet is session-only; browser persistence is forbidden." },
  { name: "indexedDB", message: "UV Fleet is session-only; IndexedDB is forbidden." },
  { name: "cookieStore", message: "UV Fleet must not persist state in cookies." },
];

const aliasOnlyImportRule = {
  group: ["./**", "../**"],
  message: "Use the @/ alias for source imports; relative source imports are forbidden.",
};

const localOnlySyntax = [
  {
    selector: "MemberExpression[object.name='window'][property.name='sessionStorage']",
    message: "UV Fleet must not use sessionStorage.",
  },
  {
    selector: "MemberExpression[object.name='window'][property.name='indexedDB']",
    message: "UV Fleet must not use IndexedDB.",
  },
  {
    selector: "MemberExpression[object.name='document'][property.name='cookie']",
    message: "UV Fleet must not read or write cookies.",
  },
  {
    selector: "CallExpression[callee.object.name='navigator'][callee.property.name='sendBeacon']",
    message: "Telemetry/beacon uploads are forbidden.",
  },
  {
    selector: "NewExpression[callee.name='WebSocket']",
    message: "Browser connections must stay behind the local typed API client.",
  },
  {
    selector: "NewExpression[callee.name='EventSource']",
    message: "Browser connections must stay behind the local typed API client.",
  },
];

export default defineConfig(
  {
    ignores: ["dist/**", "coverage/**", "src/domain/api/generated/**"],
  },
  js.configs.recommended,
  ...tseslint.configs.strictTypeChecked,
  ...tseslint.configs.stylisticTypeChecked,
  reactHooks.configs.flat.recommended,
  {
    files: ["src/**/*.{ts,tsx}"],
    languageOptions: {
      globals: globals.browser,
      parserOptions: {
        projectService: true,
        tsconfigRootDir: import.meta.dirname,
      },
    },
    plugins: {
      "jsx-a11y": jsxA11y,
    },
    rules: {
      ...jsxA11y.flatConfigs.recommended.rules,
      ...productionGuardrails,
      ...typedRules,
      "no-console": "error",
      "no-restricted-globals": ["error", ...localOnlyGlobals],
      "no-restricted-imports": ["error", { patterns: [aliasOnlyImportRule] }],
      "no-restricted-syntax": ["error", ...localOnlySyntax],
    },
  },
  {
    files: ["src/**/*.{ts,tsx}"],
    ignores: ["src/app/createApiClient.ts"],
    rules: {
      "no-restricted-syntax": [
        "error",
        ...localOnlySyntax,
        {
          selector: "CallExpression[callee.name='fetch']",
          message: "Use ApiClientProvider instead of calling fetch directly.",
        },
      ],
    },
  },
  {
    files: ["src/components/common/**/*.{ts,tsx}"],
    rules: {
      "no-restricted-imports": [
        "error",
        { patterns: [aliasOnlyImportRule, { group: ["@/app/**", "@/domain/**", "@/features/**"], message: "Common UI primitives must not depend on application or business layers." }] },
      ],
    },
  },
  {
    files: ["src/domain/**/*.{ts,tsx}"],
    rules: {
      "no-restricted-imports": [
        "error",
        {
          paths: [
            { name: "react", message: "Domain must remain framework-agnostic." },
            { name: "react-dom", message: "Domain must remain framework-agnostic." },
            { name: "react-i18next", message: "Domain must remain framework-agnostic." },
            { name: "i18next", message: "Domain must remain translation-framework-agnostic." },
          ],
          patterns: [aliasOnlyImportRule, { group: ["@/app/**", "@/components/**", "@/features/**", "@/i18n/**"], message: "Domain must not depend on UI/application layers." }],
        },
      ],
    },
  },
  {
    files: ["src/features/*/hooks/*.ts"],
    rules: {
      "no-restricted-syntax": [
        "error",
        ...localOnlySyntax,
        { selector: "TryStatement", message: "Feature hooks must delegate async read/write error lifecycle to canonical infrastructure." },
        { selector: "CallExpression[callee.property.name='then']", message: "Feature hooks must not own promise-chain lifecycle." },
        { selector: "CallExpression[callee.property.name='catch']", message: "Feature hooks must not own promise-chain lifecycle." },
        { selector: "CallExpression[callee.name='setInterval']", message: "Feature hooks must not own polling timers." },
        { selector: "CallExpression[callee.name='setTimeout']", message: "Feature hooks must not own polling timers." },
        { selector: "CallExpression[callee.object.name='window'][callee.property.name='setInterval']", message: "Feature hooks must not own polling timers." },
        { selector: "CallExpression[callee.object.name='window'][callee.property.name='setTimeout']", message: "Feature hooks must not own polling timers." },
      ],
    },
  },
  {
    files: ["src/app/pages/**/*.{ts,tsx}"],
    rules: {
      "no-restricted-imports": [
        "error",
        {
          patterns: [
            aliasOnlyImportRule,
            {
              group: ["@/features/*/components/**", "@/features/*/hooks/**", "@/features/*/model", "@/features/*/model/**"],
              message: "App pages must import a feature through its named *Feature.ts public root.",
            },
          ],
        },
      ],
    },
  },
  {
    files: ["src/**/*.test.{ts,tsx}"],
    rules: {
      "max-lines": ["error", { max: 600, skipBlankLines: true, skipComments: true }],
      "max-lines-per-function": "off",
      "max-statements": "off",
    },
  },
);
