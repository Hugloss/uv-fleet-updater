# Adding an API

Routes should be thin:

1. validate request model;
2. call one service operation;
3. return a typed model;
4. translate expected errors through the standard API error envelope.

After public contract changes:

```bash
make generate
make check-generated
```

Frontend API calls belong only in `ux/src/api/client.ts`; components consume typed client methods.
