# Native engine

`src/uv_fleet/engine/` is the single deterministic engine for GUI and CLI.

- `command.py`: typed cancellable subprocess execution
- `context.py`: immutable operation context
- `git.py`: Git inspection/fingerprint helpers
- `project.py`: project/policy inspection
- `reporting.py`: canonical report/provenance builders
- `operations/`: Init/Plan/Update/Verify/Prepare Review implementations plus focused `command_execution.py`, `readiness.py`, and `validation.py` owners
- `runner.py`: action dispatch into those focused operations

Do not add a shell or alternate compatibility engine. Tests should fake the narrow command owner used by the behavior under test or use temporary Git repositories. Do not create a new aggregate `common.py`/`utils.py` test seam.
