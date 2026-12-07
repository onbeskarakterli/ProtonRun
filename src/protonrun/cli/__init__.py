"""ProtonRun version and development entry point."""

import sys
from argparse import ArgumentParser, Namespace
from importlib.metadata import distribution

from protonrun.cli.development import add_launch_parser, launch


def main() -> None:
    package = distribution("protonrun")
    parser = ArgumentParser(description=package.metadata["Summary"])
    parser.add_argument("--version", action="version", version=package.version)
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
