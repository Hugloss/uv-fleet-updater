# Troubleshooting

## App will not start

Run:

```bash
uv run uv-fleet doctor
```

UV Fleet requires Python 3.12+, Git and uv 0.12.3+.

## A repository needs attention

Use the Fleet Attention Center. Expand **Technical details** only when needed, fix the repository, then **Recheck affected**.

## A run looks stuck

Open the current run and cancel it. Execution cancellation terminates the child process group and releases the SQLite execution lease.

For contributor diagnosis:

```bash
uv run uv-fleet dev explain-run <run-id>
uv run uv-fleet dev architecture
```

## Generated API files are stale

```bash
make generate
make check-generated
```
