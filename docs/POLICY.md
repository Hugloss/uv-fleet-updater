# Effective policy and provenance

UV Fleet records the exact policy that governed every included operation. This is separate from toolchain provenance: two runs can use the same Git/uv/Python versions but still produce different results under different update policy.

## Canonical model

```text
PolicySnapshot
├── policy_id        deterministic hash
├── captured_at      timezone-aware timestamp
├── values           effective settings
└── sources          where each effective setting came from
```

`OperationProvenance.policy_id` must match the attached `PolicySnapshot.policy_id`.

## Precedence

Resolution, prerelease, and dependency cooldown can come from more than one layer. Their canonical precedence is:

```text
UV_FLEET_* fleet override
        ↓
UV_* environment policy
        ↓
pyproject.toml [tool.uv]
        ↓
builtin default / absent
```

The final value and the winning source are both recorded.

## Settings captured

The effective policy records:

- Git remote selection and default-branch policy
- whether a remote is required
- the verification test command
- audit capability/failure policy
- audit and Git network timeouts
- dependency cooldown (`exclude-newer`)
- uv malware-check policy
- workspace mode and derived workspace scope
- resolution and prerelease strategy
- index policy
- project `tool.uv.required-version`
- fleet minimum uv version
- Python-pin requirement

## Sources

`PolicySource` distinguishes:

- `FLEET_POLICY`
- `UV_ENVIRONMENT`
- `PROJECT`
- `BUILTIN_DEFAULT`
- `DERIVED`
- `AMBIENT_OR_DEFAULT`
- `ABSENT`

The source map is validated. For example, an absent cooldown must use `ABSENT`, project index configuration must use `PROJECT`, and workspace scope must use `DERIVED`.

## Fleet provenance

A fleet run may legitimately contain several effective policy IDs because project-level uv configuration can differ between repositories. Those IDs remain owned by the run's immutable operation reports. `FleetSnapshot.provenance.policy_ids` derives the exact set represented by the snapshot; `FleetRunState` and run events do not copy policy provenance.

The browser provenance strip displays the number of effective policies represented by the current snapshot. Detailed operation JSON contains the complete values/source map.

## Standalone CLI / mani

`mani run policy` prints the current effective policy ID and source information for precedence-sensitive settings. Standalone shell defaults are compatibility copies only; `make architecture` verifies them against `core.policy.DEFAULT_ENGINE_ENV`.

## Excluded repositories

Exclusion happens before repository/project inspection. An excluded repo therefore has no repository-specific `PolicySnapshot`. This is intentional and preserves the zero-inspection exclusion contract.
