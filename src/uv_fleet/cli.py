from __future__ import annotations

from uv_fleet.application import ApplicationRuntime
from uv_fleet.cli_developer import run_state_free_developer_command
from uv_fleet.cli_parser import build_parser
from uv_fleet.cli_runtime import run_stateful_command


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "serve":
        import uvicorn

        uvicorn.run("uv_fleet.api.app:app", host=args.host, port=args.port, reload=False)
        return 0

    developer_result = run_state_free_developer_command(args)
    if developer_result is not None:
        return developer_result

    runtime = ApplicationRuntime.build()
    try:
        result = run_stateful_command(runtime, args)
        if result >= 0:
            return result
        parser.print_help()
        return 0
    finally:
        runtime.shutdown(wait_for_runs=False)
