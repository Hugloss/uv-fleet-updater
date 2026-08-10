# Generated files

Only the API boundary is generated:

```text
Python Pydantic/API models
  -> ux/openapi.json
  -> ux/src/domain/api/generated/schema.d.ts
  -> ux/src/domain/api/generated/enums.ts
  -> ux/src/domain/api/generated/contracts.json
```

`schema.d.ts` provides strict TypeScript payload types. `enums.ts` provides generated runtime enums. `contracts.json` is the runtime validation source consumed by `domain/api/contracts.ts`, so request and response validation stays aligned with the same OpenAPI SSOT.

Do not edit generated files manually.

```bash
make generate
make check-generated
```
