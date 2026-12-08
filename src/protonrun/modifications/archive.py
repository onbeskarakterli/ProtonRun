"""Read explicitly declared, integrity-checked files from a local ZIP."""

from hashlib import sha256
from io import BytesIO
from stat import S_IFMT, S_IFREG
from zipfile import BadZipFile, ZipFile, ZipInfo

from protonrun.modifications.model import MAX_FILE_BYTES, MAX_FILES, MAX_TOTAL_BYTES, parts


def members(archive: ZipFile) -> dict[str, ZipInfo]:
    entries: dict[str, ZipInfo] = {}
    distinct: set[str] = set()
    listed = archive.infolist()
    check_limits(listed)
    for info in listed:
        path = info.orig_filename.removesuffix("/") if info.is_dir() else info.orig_filename
        parts(path)
        key = path.casefold()
        if key in distinct:
            raise ValueError("ZIP contains colliding paths")
        distinct.add(key)
        check_member(info)
        if not info.is_dir():
            entries[path] = info
    if any(child.startswith(path.casefold() + "/") for path in entries for child in distinct):
        raise ValueError("ZIP file shadows an archive directory")
    return entries


def check_limits(entries: list[ZipInfo]) -> None:
    if len(entries) > MAX_FILES or sum(item.file_size for item in entries) > MAX_TOTAL_BYTES:
        raise ValueError("ZIP exceeds archive limits")


def check_member(info: ZipInfo) -> None:
    expected_type = 0o40000 if info.is_dir() else S_IFREG
    if S_IFMT(info.external_attr >> 16) not in {0, expected_type} or info.flag_bits & 1:
        raise ValueError("ZIP contains a link, special file, or encrypted entry")
    if info.file_size > MAX_FILE_BYTES:
        raise ValueError("ZIP member exceeds the file size limit")


def read_zip(data: bytes, *, digest: str, requested: tuple[str, ...]) -> dict[str, bytes]:
    """Return requested files after verifying the source archive and layout."""
    if len(data) > MAX_TOTAL_BYTES or sha256(data).hexdigest() != digest:
        raise ValueError("ZIP failed size or SHA-256 verification")
    if not requested or len(set(requested)) != len(requested):
        raise ValueError("ZIP requires a unique list of requested files")
    try:
        with ZipFile(BytesIO(data)) as archive:
            entries = members(archive)
            if not set(requested) <= entries.keys():
                raise ValueError("Requested files are missing from verified ZIP")
            return {path: member_content(archive, entries[path]) for path in requested}
    except (BadZipFile, NotImplementedError, RuntimeError) as error:
        raise ValueError("Unsupported or invalid ZIP content") from error


def member_content(archive: ZipFile, info: ZipInfo) -> bytes:
    with archive.open(info) as stream:
        data = stream.read(info.file_size + 1)
    if len(data) != info.file_size:
        raise ValueError("ZIP member does not match declared size")
    return data
