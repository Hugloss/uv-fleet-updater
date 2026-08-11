# Adding a capability — golden path

Do not begin by searching for every `OperationAction` use. Ask the repository to show the path first:

```bash
uv run uv-fleet dev capability show dependency-update
```

For a new capability, generate an implementation packet:

```bash
uv run uv-fleet dev capability scaffold \
  --id hello-world \
  --action status \
  --runner ENGINE \
  --label "Hello world" \
  --description "Demonstrate the capability golden path." \
  --output /tmp/hello-world-capability
```

The packet contains the exact definition owner, implementation owner, adapter family, target-selection owner, definition snippet, focused test skeleton and completion checklist.

## Normal steps

1. Add/choose typed target vocabulary only when the capability truly needs a new target shape.
2. Register one immutable `CapabilityDefinition` in the narrow owning module:
   - `capability_engine_definitions.py`
   - `capability_campaign_definitions.py`
   - `capability_recipe_definitions.py`
   - `capability_migration_definitions.py`
3. Reuse an existing runner family. Add a new adapter family only when execution semantics are genuinely different.
4. Reuse an existing `FleetTargetSelector` rule where possible; add a selector only for a new domain eligibility rule.
5. Implement effects in the owning engine/integration layer.
6. Add focused registry/domain/execution tests.
7. Use `uv run uv-fleet dev capability show <new-id>` to verify the resolved ownership path.
8. Run `make architecture`; regenerate contracts only when public API models changed.

## What a normal capability must not require

- a new branch in `FleetService`;
- a new branch in `FleetRunManager`;
- a special Journal commit path;
- a special frontend concurrency path;
- colocating `CapabilityDefinition` with an effectful adapter;
- bypassing `ExecutionCommitBoundary`.

If one of those appears necessary, stop and inspect the architecture rule/decision before adding the exception.
