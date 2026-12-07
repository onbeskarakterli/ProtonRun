"""Run every portable quality gate using the active development environment."""

import subprocess
import sys
from pathlib import Path

from scripts.architecture import check_repository, repository_paths
from scripts.check_docs import documentation_issues
from scripts.check_package import build_and_verify, unexpected_artifacts


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    issues = [
        *(f"Unexpected build artifact: {item}" for item in unexpected_artifacts(root)),
        *check_repository(root),
        *documentation_issues(root, repository_paths(root)),
    ]
    if issues:
        raise SystemExit("\n".join(issues))

    commands = [
        ["ruff", "format", "--check", "."],
        ["ruff", "check", "."],
        ["mypy"],
        ["coverage", "run", "-m", "pytest"],
        ["coverage", "report"],
    ]
    for command in commands:
        print("+ python -m", *command, flush=True)
        subprocess.run([sys.executable, "-m", *command], cwd=root, check=True)
    subprocess.run(["git", "diff", "--check", "HEAD"], cwd=root, check=True)
    build_and_verify(root)


if __name__ == "__main__":
    main()
