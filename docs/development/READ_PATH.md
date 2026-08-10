# Read path

Always capture one durable read cut first:

```python
view = local_state.read_view()
```

Use the contained `JournalReadView` and pure `core/projections/` functions to derive current state. Do not query the mutable journal repeatedly while assembling one response.

Projection ownership:

- `projections/explanation.py` — operation/guidance explanations
- `projections/repository.py` — readiness and repository view
- `projections/attention.py` — active attention groups
- `projections/review.py` — review readiness
- `projections/provenance.py` — snapshot source lineage
- `projections/fleet.py` — summary and final fleet snapshot
