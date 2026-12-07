"""ProtonRun version and development entry point."""

import sys
from argparse import ArgumentParser, Namespace

from protonrun.cli.development import add_launch_parser, launch
from protonrun.infrastructure.runtime import project_metadata


def main() -> None:
    version, description = project_metadata()
    parser = ArgumentParser(description=description)
    parser.add_argument("--version", action="version", version=version)
    subcommands = parser.add_subparsers(dest="command")
    add_launch_parser(
        subcommands.add_parser("launch", help="Development launch using installed Proton")
    )
    args: Namespace = parser.parse_args()
    if args.command is None:
        parser.print_help()
        return
    try:
        code = launch(args)
    except (ValueError, OSError, RuntimeError) as error:
        print(f"protonrun: {error}", file=sys.stderr)
        code = 1
    raise SystemExit(code)
