"""ProtonRun version and development entry point."""

import os
import sys
from argparse import ArgumentParser, Namespace

from protonrun.cli.development import add_launch_parser, launch
from protonrun.cli.graphics import show_catalog, show_hardware
from protonrun.infrastructure.runtime import project_metadata


def main() -> None:
    version, description = project_metadata()
    parser = ArgumentParser(description=description)
    parser.add_argument("--version", action="version", version=version)
    subcommands = parser.add_subparsers(dest="command")
    add_launch_parser(
        subcommands.add_parser("launch", help="Development launch using installed Proton")
    )
    subcommands.add_parser("hardware", help="Inspect host GPUs and graphics capabilities")
    subcommands.add_parser("graphics-options", help="List graphics controls and requirements")
    args: Namespace = parser.parse_args()
    if args.command is None:
        parser.print_help()
        return
    try:
        if args.command == "hardware":
            show_hardware(os.environ)
            return
        if args.command == "graphics-options":
            show_catalog()
            return
        code = launch(args)
    except (ValueError, OSError, RuntimeError) as error:
        print(f"protonrun: {error}", file=sys.stderr)
        code = 1
    raise SystemExit(code)
