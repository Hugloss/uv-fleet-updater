# Development

```bash
make setup
make dev
```

The frontend intentionally keeps npm peer validation enabled. `eslint-plugin-jsx-a11y` 6.10.2 declares an ESLint peer range only through v9, so `eslint` and `@eslint/js` are pinned together at `9.39.5`. The repository also keeps the scoped resolution requested for the plugin:

```json
{
  "overrides": {
    "eslint-plugin-jsx-a11y": {
      "eslint": "$eslint"
    }
  }
}
```

The override binds dependency resolution to the compatible root ESLint dependency; under npm 10 it is **not** a substitute for a peer range that excludes the selected major. Do **not** use `--legacy-peer-deps`, `force`, or an `.npmrc` relaxation to run ESLint v10 while the plugin still excludes it. `make setup` remains ordinary `npm install` and `make locks` remains `npm install --package-lock-only`. When upstream jsx-a11y declares support for a newer ESLint major, update the root ESLint pair first, prove a normal strict install/lock, then remove this compatibility guard if it is no longer useful.

Useful contributor commands:

```bash
uv run uv-fleet dev architecture
uv run uv-fleet dev explain-run <run-id>
make architecture
make generate
make check-generated
make check
```

The project has one native Python engine. There is no standalone compatibility engine.
