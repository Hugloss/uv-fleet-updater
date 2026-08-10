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

const localOnlySyntax = [
  {
    selector: "MemberExpression[object.name='window'][property.name='localStorage']",
    message: "UV Fleet must not use localStorage.",
  },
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
    ignores: ["dist/**", "coverage/**", "src/api/generated/**"],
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
      "no-restricted-syntax": ["error", ...localOnlySyntax],
    },
  },
  {
    files: ["src/**/*.{ts,tsx}"],
    ignores: ["src/api/**"],
    rules: {
      "no-restricted-syntax": [
        "error",
        ...localOnlySyntax,
        {
          selector: "CallExpression[callee.name='fetch']",
          message: "Use the typed local API client in src/api instead of calling fetch directly.",
        },
      ],
    },
  },
  {
    files: ["src/components/**/*.{ts,tsx}"],
    rules: {
      "no-restricted-imports": [
        "error",
        { patterns: [{ group: ["@/features/**", "@/pages/**"], message: "Shared components must not depend on features or pages." }] },
      ],
    },
  },
  {
    files: ["src/api/**/*.{ts,tsx}"],
    rules: {
      "no-restricted-imports": [
        "error",
        { patterns: [{ group: ["@/components/**", "@/features/**", "@/pages/**"], message: "The API layer must not depend on UI layers." }] },
      ],
    },
  },
  {
    files: ["src/features/**/*.{ts,tsx}"],
    rules: {
      "no-restricted-imports": [
        "error",
        { patterns: [{ group: ["@/pages/**"], message: "Features must not depend on pages." }] },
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
