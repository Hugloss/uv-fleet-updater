# UV Fleet quickstart

This guide is for someone using UV Fleet for the first time. You do **not** need to understand the internal architecture, SQLite journal, capability registry, or `mani` adapter to use the app safely.

## 1. Install and start the app

Requirements:

- Python 3.12+
- `uv` 0.12.3+
- Git
- Node 22.13+
- npm

From the UV Fleet repository:

```bash
make setup
make dev
```

Then open:

```text
http://127.0.0.1:5173
```

The React UI is the normal user interface. FastAPI runs locally on `127.0.0.1:8787` behind it.

## 2. Add your repositories

On the first screen, choose **Add folder** and select the parent folder that contains your Git repositories.

UV Fleet discovers Git repositories with `pyproject.toml`. You can add or remove repository folders later from **Settings → Repository locations**.

## 3. Select what you want to work on

The **Fleet** page is the normal place to work.

Repositories are selected by default. You can:

- select all repositories;
- select only repositories that are ready;
- select only repositories with issues;
- search and select individual repositories.

Only the selected repositories are used by the guided maintenance action.

## 4. Follow the recommended next action

The normal workflow is:

```text
Select repositories
        ↓
Check fleet
        ↓
Resolve issues
        ↓
Preview updates
        ↓
Update repositories
        ↓
Inspect results
        ↓
Prepare review
```

You normally do **not** need to choose between low-level actions yourself. UV Fleet shows one recommended next action.

### Check fleet

This is the fast safety/readiness check. It checks Git state, uv configuration, lockfile readiness, and the conditions required before updating.

If a repository needs attention, read:

- **What happened**
- **What this means**
- **What to do**

Fix the actual repository problem, then recheck that repository. UV Fleet does not reset, stash, or hide problems just to make the fleet look healthy.

### Preview updates

When the selected repositories are ready, choose **Preview updates**. This calculates the dependency changes without applying them.

### Update repositories

After a current successful preview, choose **Update repositories**. Watch the current run panel for per-repository results.

### Prepare review

Verified updates can be prepared for review. UV Fleet may create a **local branch and local commit** for verified changes. It does **not** push, open a remote pull request, or merge anything.

## 5. Where did the advanced features go?

They are still available, but they no longer crowd the main Fleet screen.

- **History** — inspect exact durable past run results.
- **Tools** — dependency campaigns, security, automation, and optional specialist tools.
- **Settings** — language, repository folders, notifications, and experience level.
- **Help** — task-oriented explanations for the normal workflow.

The default experience is **Standard**. Enable **Settings → Experience level → Advanced** to reveal:

- Python-version campaigns;
- dependency-group campaigns;
- UV Command Center;
- Adopt UV;
- technical repository columns;
- system health, privacy details, and snapshot provenance.

## If something fails

Do not use destructive Git commands just to clear an error.

Start with the explanation in the Fleet page. For deeper evidence:

1. open the current/last run result;
2. open **History** for the exact operation report;
3. expand **Technical details** only when needed;
4. open **Settings → Advanced** if UV Fleet itself reports a tooling problem.

See [Troubleshooting](TROUBLESHOOTING.md) for specific failure classes.

## CLI / mani users

The `mani` adapter still exists for advanced or scripted workflows, but it is **not required** to learn or operate the React application. See the development/architecture documentation if you intentionally want the CLI adapter.
