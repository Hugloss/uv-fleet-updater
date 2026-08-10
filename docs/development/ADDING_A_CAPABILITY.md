# Adding a capability

For an ordinary capability:

1. Add/choose its typed target vocabulary.
2. Register one `CapabilityPolicy` in `core/capabilities.py`.
3. Implement the runner/parser in the owning integration family.
4. Add focused domain + integration tests.
5. Regenerate contracts with `make generate` if public models changed.

A normal capability should **not** require new branches in `FleetService`, `FleetRunManager`, or React's execution lifecycle.
