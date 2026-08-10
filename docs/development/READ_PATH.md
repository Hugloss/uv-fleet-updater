# Read path

Always capture one durable read cut first:

```python
view = local_state.read_view()
```

Use the contained `JournalReadView`, which owns one request-local `JournalProjectionContext`, and pure `core/projections/` functions to derive current state. The projection context indexes the pinned event cut and folds each run once; it is derived memory, never durable truth. Do not query the mutable journal repeatedly or refold the same run while assembling one response.

Projection ownership:

- `projections/explanation.py` — operation/guidance explanations
- `projections/repository.py` — readiness and repository view
- `projections/attention.py` — active attention groups
- `projections/review.py` — review readiness
- `projections/provenance.py` — snapshot source lineage
- `projections/fleet.py` — summary and final fleet snapshot
