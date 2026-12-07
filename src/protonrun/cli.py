"""Expose the installed package version during infrastructure development."""

from argparse import ArgumentParser
from importlib.metadata import distribution


def main() -> None:
    package = distribution(__package__ or "protonrun")
    parser = ArgumentParser(description=package.metadata["Summary"])
    parser.add_argument("--version", action="version", version=package.version)
    parser.parse_args()
    parser.print_help()


if __name__ == "__main__":
    main()
