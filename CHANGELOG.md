# Changelog

## 4.0.0 - 2026-08-07

### Determinism, junior UX, and agent safety

- Added strict normal-update invariants: the default branch/`HEAD` position must not move and `uv.lock` must be the only Git-visible file allowed to change.
- Added lock-drift detection by hashing the resolved `uv.lock` immediately after resolution and rechecking it after sync, audit, and pytest.
- Added Python/toolchain baseline reporting: `requires-python`, `.python-version`, selected interpreter, fleet uv minimum, and repository `tool.uv.required-version` visibility.
- Added `python-status` and explicit `python-pin` tasks; optional fleet policy can require committed Python pins.
- Added effective resolution-policy reporting for resolution strategy, prereleases, dependency cooldown, and project index configuration.
- Replaced simple version-only PEP 751 diffs with direct/transitive classification plus source and artifact-change detection.
- Expanded audit states to distinguish `PASSED`, `VULNERABILITIES_FOUND`, `UNAVAILABLE`, and `NOT_SUPPORTED`.
- Added a standard-library audit timeout so vulnerability-service/network failures cannot stall a fleet run indefinitely.
- Added a standard-library Git network timeout for fetch/default-branch discovery so unreachable remotes become explicit readiness failures.
- Added optional `verify-lowest`, which tests `lowest-direct` resolution in an isolated Git worktree.
- Added read-only parallel mani specs while keeping mutation/recovery tasks serial.
- Added per-run IDs to JSON reports and fleet-level verdict/count summaries.
- Reports and doctor output now record the `uv-fleet-updater` version alongside uv/Git/Python tool versions.
- Aggregate reports now select the newest run ID by default to prevent stale/current fleet results from being mixed; `--run-id` and `--all-runs` are available for diagnostics.
- Added retry reporting (`mani run retry` and aggregate `--retry-file`).
- Added `status` and workspace-level `help` tasks for beginner discovery.
- Added junior-focused `docs/QUICKSTART.md`, `docs/SAFETY.md`, and `docs/TROUBLESHOOTING.md`.
- Added comprehensive `AGENTS.md` with safe/forbidden agent operations and deterministic acceptance criteria.
- Reworked README around the three-command mental model and command safety map.
- Added standard-library `uv-fleet-inspect.py` so structured TOML/PEP 751 analysis is not embedded in Bash.
- Internal Python helpers now run with `python3 -S` so ambient site/custom startup hooks cannot affect deterministic metadata/report operations.

## 3.0.0 - 2026-08-07

### Deterministic public workflow

- Added first-class `plan` using `uv lock --upgrade --dry-run`.
- Generalized Git handling from hard-coded `main/master` to automatic remote default-branch discovery with explicit overrides.
- Generalized remote selection and added optional local-only operation.
- Made `git-ready` non-mutating with respect to branch/upstream/worktree state.
- Added Git repository-root validation to prevent accidentally treating a workspace member/subdirectory as a fleet repository.
- Added workspace/monorepo awareness with `auto`, `root`, and `all` scopes.
- Replaced private `uv.lock` package parsing with before/after PEP 751 `pylock.toml` exports for dependency summaries.
- Added external JSON reports with tool versions, policy, Git state, dependency state, validation gates, reasons, and next actions.
- Added aggregate table/Markdown/JSON report helper.
- Moved report/SBOM state outside managed repositories by default so reporting cannot dirty Git.
- Added configurable dependency cooldown via `UV_FLEET_EXCLUDE_NEWER`.
- Added optional uv malware-check policy passthrough.
- Added audit capability/failure policy.
- Added external CycloneDX SBOM export.
- Added safe `uv-rollback`, allowed only when `uv.lock` is the sole Git-visible change.
- Added `cleanup-interactive`; retained `cleanup-preview` and explicit destructive ignored-only `cleanup`.
- Added `policy` and expanded `uv-doctor` capability reporting.
- Added capability gates for dry-run resolution and standardized pylock export.
- Expanded tests to 17 integration/smoke scenarios.

## 2.0.0 - 2026-08-07

- Introduced deterministic `init -> update` baseline workflow.
- Added clean default-branch preparation and remote synchronization checks.
- Added explicit execution status/repository verdict reporting.
- Added `uv.lock`, test, audit, and environment states.
- Replaced custom recursive cleanup with `git clean -X` workflows.

## 1.0.0 - 2026-08-07

- Initial mani-based uv fleet dependency updater.
