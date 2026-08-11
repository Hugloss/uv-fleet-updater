# Getting started in the GUI

UV Fleet is designed so a junior developer can perform normal fleet maintenance without understanding its internal state model.

## The five pages

### Fleet

Your everyday workspace. Select repositories and follow the recommended maintenance step.

### History

Use this only when you need to inspect an earlier run or technical evidence.

### Tools

Special-purpose workflows. Standard mode shows dependency targeting, security, and automation. Advanced mode reveals Python campaigns, dependency groups, the full UV Command Center, and migration.

### Settings

Manage repository locations, language, browser notifications, and Standard/Advanced experience mode. Technical diagnostics are collapsed under Advanced.

### Help

Task-oriented explanations for checks, updates, issues, results, and review preparation.

## Standard mode is intentional

Standard mode hides information that is useful for debugging the application but unnecessary for normal dependency maintenance. It does not remove safety checks or change backend behavior.

Backend state remains canonical. The UI only changes presentation and selection of repositories for the next action.

## If UV Fleet starts in degraded safe mode

UV Fleet may keep the UI/API available while blocking mutations if startup reconciliation or invariant proof finds unsafe durable state. Open **Recovery** or inspect **Settings → Advanced** to see the invariant codes and repair-plan guidance. Reconcile/inspect the evidence; do not delete Journal facts or force-release a lease just to clear the warning.

Once the proof is healthy, manual operations can proceed. Restart UV Fleet to resume periodic workflow scheduling after a degraded startup. This restart requirement is intentional: recovery inspection never silently restarts background mutation behavior.
