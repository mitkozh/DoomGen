"""WAD files, and archives with the same content."""

from __future__ import annotations

import struct
from dataclasses import dataclass
from functools import cached_property
from itertools import pairwise
from pathlib import Path
from zipfile import BadZipFile

from doomgen.wad.archive import MAGIC, MAX_NAME, pack, to_files, to_lumps, unpack

NODE_LUMPS = frozenset({"SEGS", "SSECTORS", "NODES", "ZNODES", "REJECT", "BLOCKMAP"})
"""Lumps that a node builder adds to a map."""
MAP_LUMPS = NODE_LUMPS | {
    "THINGS",
    "LINEDEFS",
    "SIDEDEFS",
    "VERTEXES",
    "SECTORS",
    "BEHAVIOR",
    "SCRIPTS",
    "TEXTMAP",
    "ENDMAP",
}


_HEADER = struct.Struct("<4sii")
_ENTRY = struct.Struct("<ii8s")


class InvalidWad(ValueError):
    """The file is not a WAD or an archive, or a part of it is missing."""


@dataclass(frozen=True)
class WadFile:
    """The lumps of a WAD in order, as names may repeat."""

    lumps: tuple[tuple[str, bytes], ...]

    @classmethod
    def read(cls, path: str | Path) -> WadFile:
        """The lumps of a WAD or an archive (`.pk3`).

        Raises `InvalidWad` unless the file is complete.
        """
        return cls.from_bytes(Path(path).read_bytes(), str(path))

    @classmethod
    def from_bytes(cls, data: bytes, name: str = "the data") -> WadFile:
        """Raises `InvalidWad`, which calls the data by its `name`."""
        if data.startswith(MAGIC):
            return cls._from_archive(data, name)
        if len(data) < _HEADER.size or data[:4] not in (b"PWAD", b"IWAD"):
            raise InvalidWad(f"{name} is not a WAD")
        _, count, directory = _HEADER.unpack_from(data)
        end = directory + _ENTRY.size * count
        if count < 0 or directory < _HEADER.size or end > len(data):
            raise InvalidWad(f"{name} has no complete directory")

        lumps = []
        for start, size, raw in _ENTRY.iter_unpack(data[directory:end]):
            label = raw.split(b"\0")[0].decode("ascii", "replace").upper()
            if size < 0 or start < 0 or (size and start + size > len(data)):
                raise InvalidWad(f"{name} has only a part of {label}")
            lumps.append((label, data[start : start + size]))
        return cls(tuple(lumps))

    @classmethod
    def _from_archive(cls, data: bytes, name: str) -> WadFile:
        try:
            files = unpack(data)
        except BadZipFile as error:
            raise InvalidWad(f"{name} is not a whole archive") from error
        lumps: list[tuple[str, bytes]] = []
        others: dict[str, bytes] = {}
        for path, content in files.items():
            folder, _, file = path.rpartition("/")
            stem, _, ending = file.rpartition(".")
            if ending.lower() != "wad" or folder.lower() not in ("", "maps"):
                others[path] = content
                continue
            found = cls.from_bytes(content, path).lumps
            if folder and found:  # The file has the name of the map.
                found = ((stem.upper(), found[0][1]), *found[1:])
            lumps += found
        return cls((*to_lumps(others), *lumps))

    def save(self, path: str | Path) -> None:
        """Write a WAD, or an archive if the path ends in `.pk3`.

        Raises `ValueError` if a name is too long.
        """
        path = Path(path)
        content = self.to_archive() if is_archive(path) else self.to_bytes()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)

    def to_bytes(self) -> bytes:
        """Raises `ValueError` if a name is too long."""
        body, directory = bytearray(), bytearray()
        for name, content in self.lumps:
            if len(name) > MAX_NAME:
                raise ValueError(f"the name {name} has more than {MAX_NAME} letters")
            position = _HEADER.size + len(body) if content else 0
            directory += _ENTRY.pack(position, len(content), name.encode("ascii"))
            body += content
        header = _HEADER.pack(b"PWAD", len(self.lumps), _HEADER.size + len(body))
        return bytes(header + body + directory)

    def to_archive(self) -> bytes:
        """The content of a `.pk3`, with a WAD for every map.

        Raises `ValueError` if a name is too long.
        """
        files = to_files(self.others)
        if files is None:  # A WAD in the archive can have the same name twice.
            files = {"resources.wad": WadFile(tuple(self.others)).to_bytes()}
        for name, lumps in self.maps.items():
            content = WadFile(((name, b""), *lumps.items())).to_bytes()
            files[f"maps/{name}.wad"] = content
        return pack(files)

    @property
    def maps(self) -> dict[str, dict[str, bytes]]:
        """The lumps of every map, by map name; text maps go on until `ENDMAP`."""
        return self._split[0]

    @property
    def others(self) -> list[tuple[str, bytes]]:
        """The lumps that belong to no map."""
        return self._split[1]

    @cached_property
    def _split(self) -> tuple[dict[str, dict[str, bytes]], list[tuple[str, bytes]]]:
        maps: dict[str, dict[str, bytes]] = {}
        others: list[tuple[str, bytes]] = []
        current: dict[str, bytes] | None = None
        for (name, content), (following, _) in pairwise((*self.lumps, ("", b""))):
            is_open = current is not None and "TEXTMAP" in current
            if current is not None and (is_open or name in MAP_LUMPS):
                current[name] = content
                if name == "ENDMAP":
                    current = None
            elif following in ("THINGS", "TEXTMAP"):
                current = maps[name] = {}
            else:
                current = None
                others.append((name, content))
        return maps, others


def is_archive(path: str | Path) -> bool:
    """Whether a file with this name is an archive and not a WAD."""
    return Path(path).suffix.lower() == ".pk3"


def validate_wad(path: str | Path) -> tuple[bool, list[str]]:
    """Whether a WAD is complete and has a map, with what is wrong otherwise."""
    try:
        wad = WadFile.read(path)
    except (OSError, InvalidWad) as error:
        return False, [str(error)]
    issues = [] if wad.maps else [f"{path} has no maps"]
    return not issues, issues
