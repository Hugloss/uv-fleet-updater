from __future__ import annotations

from dataclasses import dataclass

from uv_fleet.core.errors import InvalidRequest


@dataclass(frozen=True, slots=True)
class ArchitectureRule:
    rule_id: str
    title: str
    owner: str
    explanation: str
    remediation: str
    check_name: str


ARCHITECTURE_RULES: tuple[ArchitectureRule, ...] = (
    ArchitectureRule("SIZE-001", "Bound source complexity", "repository", "Large files/classes/functions hide mixed ownership and make review harder.", "Split by one narrow responsibility instead of raising the limit.", "check_file_sizes"),
    ArchitectureRule("PY-001", "Bound Python shapes", "repository", "Oversized functions/classes concentrate orchestration and policy.", "Extract pure policy or an explicit owner object.", "check_python_shapes"),
    ArchitectureRule("BE-001", "Backend dependency direction", "backend", "Core/runtime must not depend upward on services or HTTP.", "Move the dependency behind a lower-layer port or into the owning upper layer.", "check_backend_boundaries"),
    ArchitectureRule("FE-001", "Frontend ownership boundaries", "frontend", "Explicit imports and feature roots prevent cycles and accidental public surfaces.", "Use @/ imports and the owning feature root; do not add barrels.", "check_frontend_boundaries"),
    ArchitectureRule("FE-002", "Local-only browser behavior", "frontend", "UV Fleet is a local application and must not grow hidden telemetry or browser persistence.", "Use approved local preferences and loopback API infrastructure only.", "check_frontend_local_only"),
    ArchitectureRule("FE-003", "Focused frontend utility ownership", "frontend", "Generic helper modules become cross-feature junk drawers.", "Name helper modules after one narrow responsibility and split broad helper surfaces.", "check_frontend_utility_ownership"),
    ArchitectureRule("FE-004", "Executable and reproducible frontend tooling", "frontend", "Architecture rules and local npm peer resolution must fail narrowly rather than rely on globally loosened install behavior.", "Keep ESLint/Dependency Cruiser/Knip wired into checks, keep the root ESLint major inside every installed plugin peer range, retain the scoped jsx-a11y override, and never add --legacy-peer-deps.", "check_frontend_tooling_contract"),
    ArchitectureRule("FE-005", "Unified frontend mutation lifecycle", "frontend", "Every write needs the same race, stale, and recoverable-error semantics.", "Return WriteCommandResult and keep mutation hooks free of local try/catch lifecycle.", "check_frontend_mutation_contract"),
    ArchitectureRule("FE-006", "Single diagnostic ownership", "frontend", "Handled failures should be redacted and recorded once.", "Record handled diagnostics only at canonical app/API boundaries.", "check_frontend_diagnostic_contract"),
    ArchitectureRule("FE-007", "Tokenized UX design system", "frontend", "Visual consistency and responsive behavior are engineering constraints.", "Use semantic theme tokens, focused stylesheets, accessibility rules, and the CSS budget.", "check_frontend_ux_contract"),
    ArchitectureRule("FE-008", "Service-free reliability gates", "frontend", "Fast deterministic app tests and quality ratchets prevent reliability regressions.", "Keep the in-memory API fixture, tiered error boundaries, coverage ratchet, and i18n audit executable.", "check_frontend_reliability_contract"),
    ArchitectureRule("FE-009", "Deterministic resource-based read lifecycle", "frontend", "Late reads and feature-owned invalidation can overwrite newer user intent or couple unrelated screens.", "Keep ReadController separate from MutationController and derive invalidated read scopes from typed ReadResource dependencies.", "check_frontend_read_contract"),
    ArchitectureRule("FE-010", "Frontend transport ownership", "frontend", "Endpoint mapping, HTTP policy, and mutation policy change independently and must not recombine.", "Keep raw fetch/retry in httpTransport, write admission/diagnostics in mutationTransport, and endpoint declarations in createApiClient.", "check_frontend_transport_contract"),
    ArchitectureRule("ERR-001", "Typed domain error semantics", "core/api/services", "Expected failures need stable meaning independent of HTTP and must not devolve into generic exception/string handling.", "Use FleetDomainError + ErrorKind and central transport mapping.", "check_error_semantics_contract"),
    ArchitectureRule("DIAG-001", "End-to-end diagnostic correlation", "api/frontend", "Handled failures must remain traceable from UI diagnostic to the originating request and causality scope.", "Propagate request IDs and causal scope through HTTP transport and appDiagnosticStore.", "check_diagnostic_correlation_contract"),
    ArchitectureRule("APP-001", "Single explicit application composition and lifecycle", "application/runtime", "API, CLI, schedulers and durable failure facts must share one statically visible process lifecycle.", "Compose through ApplicationRuntime and named build functions; do not introduce a DI registry/service locator.", "check_application_composition_contract"),
    ArchitectureRule("CLI-001", "Focused CLI command ownership", "cli", "Stateful CLI orchestration becomes hard to review when every command lives in one dispatcher.", "Keep cli.py/cli_runtime.py thin and delegate operations, state, recovery, and observability to focused owners.", "check_cli_ownership_contract"),
    ArchitectureRule("PRELIVE-001", "No compatibility or migration baggage", "repository/runtime", "UV Fleet is pre-live, so historical schemas, wrappers, aliases, and migration machinery only increase cognitive load.", "Delete obsolete surfaces outright; keep one current schema and current owner paths only.", "check_prelive_cleanliness_contract"),
    ArchitectureRule("TEST-001", "Focused test fixture ownership", "tests", "Generic test helper buckets hide setup semantics and become another junk drawer.", "Use named factories/fakes for reports, repository state, runtime composition, and adapters.", "check_test_fixture_ownership"),
    ArchitectureRule("PERSIST-001", "One runtime persistence boundary", "runtime", "Durable facts must not escape SQLite/Journal ownership.", "Write through LocalState/Journal instead of adding another store.", "check_runtime_persistence_boundary"),
    ArchitectureRule("I18N-001", "Locale parity", "frontend", "Missing translation keys are product defects, not fallback behavior.", "Add every referenced key to every supported locale.", "check_i18n_resources"),
    ArchitectureRule("SSOT-001", "Single source of truth", "core/runtime", "Snapshots/readiness/attention are derived answers and must never become shadow state.", "Persist facts only; derive read models from one pinned cut.", "check_ssot_contract"),
    ArchitectureRule("API-001", "Generated API contract parity", "api/frontend", "OpenAPI is the boundary SSOT between Python and TypeScript.", "Run make generate and never hand-edit generated contracts.", "check_api_contract_ssot"),
    ArchitectureRule("API-002", "Focused API resource ownership", "api", "A broad Fleet router makes unrelated HTTP resources share one change surface even when their services and lifecycle differ.", "Keep snapshot, runs, campaigns, command center, security, and migration routes in focused modules while preserving public URLs.", "check_api_resource_ownership_contract"),
    ArchitectureRule("STATE-001", "Typed machine-state vocabulary", "core/frontend", "Raw state strings drift silently across layers.", "Use canonical enums/generated runtime values.", "check_frontend_state_vocabulary"),
    ArchitectureRule("STATE-002", "Typed state semantics", "core", "Nullable/terminal state semantics must be modeled, not inferred.", "Use explicit domain vocabulary and contracts.", "check_typed_state_contract"),
    ArchitectureRule("PROV-001", "Operation provenance", "core", "Every result must remain attributable to its repository/run/tool context.", "Preserve provenance through every transform.", "check_provenance_contract"),
    ArchitectureRule("POLICY-001", "Policy provenance", "core", "Safety/policy decisions need explicit reasons and inputs.", "Use the canonical policy model rather than inline booleans.", "check_policy_provenance_contract"),
    ArchitectureRule("EXPLAIN-001", "Explanation SSOT", "core", "User explanations must reflect the same state machine as execution decisions.", "Derive explanations from canonical result state.", "check_explanation_ssot_contract"),
    ArchitectureRule("LINEAGE-001", "Run lineage", "core/runtime", "Fleet runs and operations must be traceable end to end.", "Carry run/operation IDs through journal and API projections.", "check_run_lineage_contract"),
    ArchitectureRule("JRN-001", "Append-only tamper-evident Journal", "runtime", "The Journal is authoritative operation history; corruption must fail closed.", "Keep append-only facts and hash verification; do not replace with mutable summaries.", "check_journal_contract"),
    ArchitectureRule("HIST-001", "History from journal facts", "runtime", "History is a read model, not separate durable state.", "Project it from JournalReadView.", "check_history_contract"),
    ArchitectureRule("UX-001", "Guided default UX", "frontend", "High-density tools remain usable when the default path stays obvious.", "Keep advanced controls secondary to the guided flow.", "check_junior_ux_contract"),
    ArchitectureRule("PRODUCT-001", "Canonical product workflow", "services/frontend", "Product workflows must reuse the same capability/execution path.", "Do not create feature-specific execution engines.", "check_product_workflow_contract"),
    ArchitectureRule("CAP-001", "Resolved capability intent ownership", "core/services", "One immutable definition owns capability semantics while one boundary resolution pins that meaning through admission/execution and adapters own effects.", "Resolve action/target once into ResolvedCapabilityIntent; never re-resolve deep in execution or colocate adapters in core.", "check_capability_registry_contract"),
    ArchitectureRule("CONTRIB-001", "Contributor contracts", "repository", "Removed architectures should not quietly return through examples or docs.", "Update the current owner and delete obsolete paths rather than adding compatibility seams.", "check_contributor_contract"),
    ArchitectureRule("AUTO-001", "Automation uses canonical campaigns", "services", "Automation must not bypass fleet admission/execution rules.", "Compose existing capability/campaign services.", "check_automation_campaign_contract"),
    ArchitectureRule("SQL-001", "SQLite durable-state contract", "runtime", "Cross-process local safety depends on one durable transaction boundary.", "Keep SQLite as the local durable coordinator.", "check_sqlite_persistence_contract"),
    ArchitectureRule("EXEC-001", "Guarded execution commit", "runtime/execution", "An adapter may return after its lease is lost; success is not commit authority.", "Commit only through ExecutionCommitBoundary, which re-proves ownership immediately before Journal commit.", "check_execution_contract"),
    ArchitectureRule("SNAP-001", "Named projection semantic ownership", "core/services", "FleetSnapshot is disposable derived state and each semantic value needs one builder authority.", "Project once through named builders from LocalStateReadView/JournalReadView; models validate structure and never re-run the projection.", "check_snapshot_projection_contract"),
    ArchitectureRule("POLICY-002", "Policy defaults stay synchronized", "repository", "Duplicated configuration defaults create silent runtime drift.", "Change the canonical policy and update generated/configured mirrors together.", "check_policy_default_consistency"),
    ArchitectureRule("REL-001", "Release version consistency", "repository", "VERSION is the release identity SSOT; Python, frontend package metadata and generated OpenAPI must match it.", "Change VERSION, run `make release-stamp`, then regenerate contracts.", "check_release_version_consistency"),
    ArchitectureRule("INT-001", "Focused recipe integration owners", "integrations", "Recipe execution, temporary command preparation, advisory parsing and report construction change for different reasons.", "Keep UvRecipeRunner orchestration-only and use the focused recipe_* owners.", "check_recipe_integration_contract"),
    ArchitectureRule("MIG-001", "Explicit migration transaction owners", "integrations", "Automatic migration combines pure command policy, effectful execution, Git publication and report construction; mixing them obscures failure boundaries.", "Keep MigrationRunner thin and route each responsibility through migration_plan/execution/git/reporting.", "check_migration_integration_contract"),
    ArchitectureRule("ENG-001", "Focused engine operation ownership", "engine", "Generic helper modules and effectful functions that also own result precedence hide separate responsibilities.", "Keep command/readiness/validation owners focused and classify update evidence through update_outcome.py.", "check_engine_operation_ownership"),
    ArchitectureRule("I18N-002", "ReasonCode explanation convention", "frontend", "A duplicated ReasonCode-to-key switch drifts from generated contracts and locale resources.", "Derive explanation keys by convention and statically audit every ReasonCode field in every locale.", "check_explanation_i18n_contract"),
    ArchitectureRule("ARCH-001", "Focused architecture contract owners", "repository", "A small runner is not enough if one contract module still owns unrelated rules.", "Keep executable architecture rules in focused *_contract.py owners; do not restore base_contract.py.", "check_architecture_contract_ownership"),
    ArchitectureRule("WF-001", "Single-observation workflow transition ownership", "services", "An asynchronous FleetRun can become terminal between two reads and scattered outcome mapping can resubmit or misclassify one step.", "Read the active FleetRun once and pass it through the pure workflow transition owner before record_version CAS.", "check_workflow_single_observation_contract"),
    ArchitectureRule("RUN-001", "Atomic run lifecycle", "runtime/services", "Logical work must have one durable claim and one serialized terminal result across workflow, FleetRun, repository and cancellation boundaries.", "Use workflow CAS claims, RUN_ADMITTED, fixed run identities, repository start claims, atomic cancellation and Journal terminalize_run; never split these boundaries again.", "check_atomic_run_contract"),
    ArchitectureRule("RUN-003", "Atomic runtime quiescence and direct-effect quarantine", "runtime/services", "Graceful shutdown and direct execution must not create crash-blind or orphaned work outside the FleetRun guarantees.", "Use one-way runtime/supervisor quiescence, drain admitted runs through durable cancellation, and claim direct effects before execution with restart quarantine for unknown outcomes.", "check_runtime_lifecycle_contract"),
    ArchitectureRule("RUN-002", "Crash-safe repository attempts", "runtime/services", "External repository effects cannot be made exactly-once by SQLite; every attempt must be durably identified before effects and uncertain outcomes must never auto-replay.", "Use deterministic repository attempt operation IDs, validate completion against the start claim, and recover interrupted effects conservatively through FleetRunRecovery.", "check_crash_consistency_contract"),
    ArchitectureRule("RUN-004", "Evidence-based recovery and invariant proof", "runtime/services/frontend", "Unknown external-effect outcomes must be classified from durable baseline evidence before retry or acknowledgement; recovery tooling must observe and plan rather than guess or force repair.", "Capture pre-effect fingerprints, reconcile into typed outcomes with CAS, audit invariants read-only, expose explicit repair plans, and keep automatic replay/rollback blocked when evidence is partial or indeterminate.", "check_recovery_reconciliation_contract"),
    ArchitectureRule("RUN-006", "Prove runtime invariants before mutation", "application/runtime", "Crash-safe execution is insufficient if startup admits new effects before durable invariants are proved healthy.", "Run restart reconciliation, record one RuntimeSafetyProof, fail closed on effect admission while degraded, and keep recovery/read surfaces available.", "check_runtime_safety_contract"),
    ArchitectureRule("RUN-007", "Transactional runtime safety cut + revision-bound admission", "runtime/services", "A safety assessment must not be torn across tables, and even a healthy cut can become stale after its read transaction closes.", "Read one RuntimeSafetyCut transaction, derive one assessment, then CAS durable_revision inside direct/Fleet/workflow admission and atomically create Fleet lease + RUN_ADMITTED.", "check_runtime_safety_epoch_contract"),
    ArchitectureRule("RUN-005", "Shared two-stage EffectAttempt lifecycle", "runtime/services", "Direct and Fleet repository effects share the same claim/effect/uncertainty semantics even though their outer orchestration differs.", "Use the shared EffectAttempt transition policy: CLAIMED -> fence -> EFFECT_STARTED -> adapter -> guarded commit/reconciliation; never collapse direct into FleetRun or erase uncertainty.", "check_effect_boundary_contract"),
)

_RULES_BY_CHECK = {rule.check_name: rule for rule in ARCHITECTURE_RULES}
_RULES_BY_ID = {rule.rule_id: rule for rule in ARCHITECTURE_RULES}


def architecture_rule_for_check(check_name: str) -> ArchitectureRule:
    return _RULES_BY_CHECK[check_name]


def architecture_rule(rule_id: str) -> ArchitectureRule:
    rule = _RULES_BY_ID.get(rule_id.upper())
    if rule is None:
        raise InvalidRequest(f"Unknown architecture rule: {rule_id}")
    return rule


def architecture_rules_report() -> str:
    return "\n".join(
        f"{rule.rule_id:<12} {rule.title:<36} owner={rule.owner}"
        for rule in ARCHITECTURE_RULES
    )


def architecture_rule_report(rule_id: str) -> str:
    rule = architecture_rule(rule_id)
    return "\n".join(
        (
            f"{rule.rule_id} — {rule.title}",
            f"Owner: {rule.owner}",
            "",
            "WHY",
            rule.explanation,
            "",
            "REMEDIATION",
            rule.remediation,
            "",
            f"Executable check: {rule.check_name}",
        )
    )
