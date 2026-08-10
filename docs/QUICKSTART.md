# Quickstart

You do not need to understand SQLite, the Journal, capabilities, or operation schemas to use UV Fleet.

## 1. Install

Requirements: Python 3.12+, `uv` 0.12.3+, Git, Node 22.13+ and npm.

```bash
make setup
```

## 2. Start

```bash
make dev
```

Open `http://127.0.0.1:5173`.

## 3. Add repositories

On the Fleet page choose the parent folder containing your repositories. Select the repositories you want to maintain.

## 4. Follow the guided flow

1. **Check fleet** — validates Git/project/tool readiness.
2. Resolve **Needs attention** items and use **Recheck affected**.
3. **Preview updates** — computes the safe update plan.
4. **Update repositories** — applies and validates dependency changes.
5. Inspect the current run/results.
6. **Prepare review** — when offered, creates a local branch and commit. It does not push.

Manual Verify, campaigns, security, migration, workflows and command recipes live under Tools/Advanced rather than the normal first-run path.

## CLI

The CLI is optional and uses the same Python implementation as the GUI:

```bash
uv run uv-fleet doctor
uv run uv-fleet run init .
uv run uv-fleet dev architecture
```
