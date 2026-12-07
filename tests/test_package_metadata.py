from pathlib import Path

import pytest

from scripts.check_package import check_metadata, project_metadata

ROOT = Path(__file__).resolve().parents[1]


def canonical_headers() -> bytes:
    project = project_metadata(ROOT)
    headers = [
        f"Name: {project['name']}",
        f"Version: {project['version']}",
        f"Summary: {project['description']}",
        f"Requires-Python: {project['requires-python']}",
        f"License-Expression: {project['license']}",
        f"Maintainer: {project['maintainers'][0]['name']}",
        *(f"Project-URL: {key}, {value}" for key, value in project["urls"].items()),
        "Requires-Dist: pytest; extra == 'dev'",
    ]
    return ("\n".join(headers) + "\n\n").encode()


def test_package_metadata_matches_canonical_source() -> None:
    check_metadata(canonical_headers(), project_metadata(ROOT))


@pytest.mark.parametrize(
    ("field", "replacement", "message"),
    [
        (b"Version", b"999.0", "Version: expected"),
        (b"License-Expression", b"MIT", "License-Expression: expected"),
        (b"Maintainer", b"Unknown", "maintainer differs"),
        (b"Project-URL", b"Repository, https://example.invalid", "URLs differ"),
        (b"Requires-Dist", b"unexpected-package", "Unexpected runtime dependency"),
    ],
)
def test_package_metadata_rejects_mismatches(
    field: bytes, replacement: bytes, message: str
) -> None:
    original = canonical_headers().splitlines()
    prefix = field + b": "
    modified = [prefix + replacement if line.startswith(prefix) else line for line in original]
    with pytest.raises(ValueError, match=message):
        check_metadata(b"\n".join(modified), project_metadata(ROOT))
