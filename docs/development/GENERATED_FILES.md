# Generated files

Machine-generated files are outputs, never edit points.

```text
Python models/capabilities
    ├── FastAPI OpenAPI → ux/openapi.json
    │                    → ux/src/api/generated/schema.d.ts
    │                    → ux/src/api/generated/enums.ts
    └── vocabulary/reason semantics → engine/generated/state-vocabulary.json
```

Commands:

```bash
make generate
make check-generated
```

`check-generated` hashes committed outputs, regenerates them, and fails if anything changed.
