from hashlib import sha256
from io import BytesIO
from stat import S_IFLNK
from zipfile import ZipFile, ZipInfo

import pytest

from protonrun.modifications.archive import read_zip


def packed(*names: str | ZipInfo) -> bytes:
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        for name in names:
            archive.writestr(name, b"synthetic")
    return buffer.getvalue()


def test_zip_checks_integrity_and_returns_only_declared_files() -> None:
    data = packed("bin/effect.dll", "bin/extra.bin")
    assert read_zip(data, digest=sha256(data).hexdigest(), requested=("bin/effect.dll",)) == {
        "bin/effect.dll": b"synthetic"
    }
    with pytest.raises(ValueError, match="SHA-256"):
        read_zip(data, digest="0" * 64, requested=("bin/effect.dll",))


@pytest.mark.parametrize(
    "unsafe",
    ["../escape", "C:/bad", "/absolute", "bin\\escape", "BIN/SAFE.DLL", "bin", "bin/a/../b"],
)
def test_zip_rejects_unsafe_unrequested_members(unsafe: str) -> None:
    data = packed("bin/safe.dll", unsafe)
    with pytest.raises(ValueError, match="Unsafe|colliding|shadows"):
        read_zip(data, digest=sha256(data).hexdigest(), requested=("bin/safe.dll",))


def test_zip_rejects_symlink_even_if_unrequested() -> None:
    link = ZipInfo("bin/unsafe-link")
    link.create_system = 3
    link.external_attr = (S_IFLNK | 0o777) << 16
    data = packed("bin/safe.dll", link)
    with pytest.raises(ValueError, match="link"):
        read_zip(data, digest=sha256(data).hexdigest(), requested=("bin/safe.dll",))
