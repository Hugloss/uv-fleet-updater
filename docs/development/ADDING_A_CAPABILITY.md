# Adding a capability

For an ordinary capability:

1. Add/choose its typed target vocabulary.
2. Register one immutable `CapabilityDefinition` in the narrow owning module (`capability_engine_definitions.py`, `capability_campaign_definitions.py`, `capability_recipe_definitions.py`, or `capability_migration_definitions.py`). Select an existing narrow target selector, or add one to `FleetTargetSelector` when the targeting rule is genuinely new.
3. Implement the runner/parser in the owning integration family.
4. Add focused domain + integration tests.
5. Regenerate contracts with `make generate` if public models changed.

A normal capability should **not** require new branches in `FleetService`, `FleetRunManager`, or React's execution lifecycle.
