# Deterministic engine

The standalone engine must work without importing FastAPI/Pydantic application code.

`uv-fleet-updater.sh` is intentionally a tiny launcher. Its shell modules are grouped by responsibility:

- `bootstrap.sh` — environment/defaults/tool helpers
- `git.sh` — Git readiness/preparation
- `project.sh` — uv/project inspection and snapshots
- `reporting.sh` — report/provenance rendering
- `readiness.sh` — Init/baseline gates
- `updates.sh` — Plan/Update/Verify/Review operations
- `commands.sh` — standalone utility commands
- `dispatch.sh` — action dispatch only

The installed application enters through typed `EngineInvocation` and `EngineRunner`, which translate a repository operation into the standalone engine contract and validate its JSON report.

Do not put all engine logic back into the launcher.
