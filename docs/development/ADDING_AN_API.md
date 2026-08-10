# Adding an API

Routes should be thin:

1. validate the Python request model;
2. call one service operation;
3. return a typed model;
4. translate expected errors through the standard API error envelope.

After public contract changes:

```bash
make generate
make check-generated
```

Frontend network access belongs only in `ux/src/app/createApiClient.ts`. Add the method to the framework-agnostic `ux/src/domain/api/ApiClient.ts` contract, validate its request body and response against the generated runtime contract, then consume it from a focused feature hook through `useApiClient()` from `ApiClientProvider`.

Do not call `fetch` from features/components, create a feature-specific backend provider, hand-write duplicate payload interfaces, or bypass `MutationController` for writes.
