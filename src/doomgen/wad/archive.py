"""Archives (`.pk3`), in which ZDoom and GZDoom find everything by its folder."""

from __future__ import annotations

import io
from collections.abc import Iterable, Iterator, Mapping
from pathlib import PurePosixPath
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from doomgen.engine.tables import FOLDERS

MAGIC = b"PK"
PNG = b"\x89PNG\r\n\x1a\n"
MAX_NAME = 8
_BACKSLASH = str.maketrans("\\", "^"), str.maketrans("^", "\\")
"""Paths cannot have the one in names of sprites, so there it is a `^`."""
_WITH_BACKSLASH = frozenset({"sprites", "voxels"})
_MARKERS = {
    f"{prefix}_{end}": folder if end == "START" else ""
    for folder, prefix in FOLDERS.items()
    for end in ("START", "END")
}


def pack(files: Mapping[str, bytes]) -> bytes:
    """An archive with files by their path, the same for the same files."""
    data = io.BytesIO()
    with ZipFile(data, "w", ZIP_DEFLATED) as archive:
        for path, content in files.items():
            archive.writestr(ZipInfo(path), content, ZIP_DEFLATED)
    return data.getvalue()


def unpack(data: bytes) -> dict[str, bytes]:
    """The files of an archive. Raises `BadZipFile` if it is damaged."""
    with ZipFile(io.BytesIO(data)) as archive:
        return {
            entry.filename: archive.read(entry)
            for entry in archive.infolist()
            if not entry.is_dir()
        }


def to_files(lumps: Iterable[tuple[str, bytes]]) -> dict[str, bytes] | None:
    """Lumps by the path for them, or None if names repeat in a folder."""
    files: dict[str, bytes] = {}
    folder = ""
    for name, content in lumps:
        if name in _MARKERS:
            folder = _MARKERS[name]
            continue
        ending = ".png" if content.startswith(PNG) else ".lmp"
        if folder in _WITH_BACKSLASH:
            name = name.translate(_BACKSLASH[0])
        path = f"{folder}/{name}{ending}" if folder else f"{name}{ending}"
        if path in files:
            return None
        files[path] = content
    return files


def to_lumps(files: Mapping[str, bytes]) -> Iterator[tuple[str, bytes]]:
    """What a WAD stores for files; those in unknown folders are left out."""
    for folder, prefix in {"": "", **FOLDERS}.items():
        found = [
            (_lump_name(path, folder), content)
            for path, content in files.items()
            if _folder(path) == folder
        ]
        if folder and found:
            yield from [(f"{prefix}_START", b""), *found, (f"{prefix}_END", b"")]
        else:
            yield from found


def _folder(path: str) -> str:
    """The first folder of a path, as further ones make no difference."""
    return PurePosixPath(path).parts[0].lower() if "/" in path else ""


def _lump_name(path: str, folder: str) -> str:
    name = PurePosixPath(path).stem.upper()[:MAX_NAME]
    return name.translate(_BACKSLASH[1]) if folder in _WITH_BACKSLASH else name
