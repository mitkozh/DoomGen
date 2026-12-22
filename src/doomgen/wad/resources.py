"""Files that a map brings along, such as its own monsters and textures."""

from __future__ import annotations

import struct
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from functools import cached_property
from pathlib import Path
from typing import TypeVar

from doomgen.engine.limits import LumpName
from doomgen.engine.things import ThingCatalog
from doomgen.storage import InvalidValue, Storable
from doomgen.wad.archive import MAX_NAME, PNG
from doomgen.wad.file import InvalidWad, WadFile

T = TypeVar("T")
_MARKERS = {
    f"{kind}_{place}": place == "START"
    for kind in ("TX", "F", "FF")
    for place in ("START", "END")
}
"""Lumps around textures and flats, and whether these begin there."""
_PNG_HEAD = 24
"""Bytes up to the end of width and height."""


@dataclass(frozen=True)
class Resources(Storable):
    """Content of the WAD besides the map."""

    decorate: str = ""
    """Definitions of monsters and items, which `Thing` then finds by name."""
    zscript: str = field(default="", kw_only=True)
    """The same in the language of GZDoom; `MAPINFO` in `lumps` gives them numbers."""
    textures: Mapping[LumpName, bytes] = field(default_factory=dict)
    """PNG images by texture name, for walls, floors and ceilings."""
    lumps: Mapping[LumpName, bytes | str] = field(default_factory=dict)
    """Any other lumps by name."""
    wads: tuple[bytes, ...] = ()
    """Whole WAD or `.pk3` files, of which everything but the maps is copied."""

    def __post_init__(self) -> None:
        super().__post_init__()
        mistakes = [
            (f"textures.{name}", "is not a PNG image")
            for name, image in self.textures.items()
            if not _is_png(image)
        ]
        try:
            _ = self.things
        except InvalidWad as error:
            mistakes.append(("wads", str(error)))
        except ValueError as error:
            mistakes.append(("zscript" if self.zscript else "decorate", str(error)))
        if mistakes:
            raise InvalidValue(*mistakes)

    @classmethod
    def from_wad(cls, *paths: str | Path) -> Resources:
        """Everything besides the maps of WAD files, such as packs of textures."""
        return cls(wads=tuple(Path(path).read_bytes() for path in paths))

    @cached_property
    def things(self) -> ThingCatalog:
        """The kinds of things in the map."""
        return ThingCatalog(*map(self._text, ("DECORATE", "ZSCRIPT", "MAPINFO")))

    @property
    def has_zscript(self) -> bool:
        return bool(self._text("ZSCRIPT").strip())

    def _text(self, name: str) -> str:
        """Everything in the lumps with this name."""
        found = [content for other, content in self.to_lumps() if other == name]
        return "\n".join(content.decode("utf-8", "replace") for content in found)

    @cached_property
    def texture_names(self) -> frozenset[str]:
        """What walls, floors and ceilings can use."""
        return frozenset({*self.textures, *_find_textures(self._copied)})

    @cached_property
    def _copied(self) -> list[tuple[str, bytes]]:
        return [
            lump
            for number, wad in enumerate(self.wads)
            for lump in WadFile.from_bytes(wad, f"file {number}").others
        ]

    def with_info(self, code: str) -> Resources:
        """The same with more in the `MAPINFO` lump, of which archives have one."""
        if not code:
            return self
        own = _encode(self.lumps.get("MAPINFO", b""))
        info = b"\n".join(filter(None, (own, _encode(code))))
        return replace(self, lumps={**self.lumps, "MAPINFO": info})

    def to_lumps(self) -> list[tuple[str, bytes]]:
        """Everything in the order in which a WAD stores it."""
        lumps = list(self._copied)
        lumps += [(name, _encode(content)) for name, content in self.lumps.items()]
        for name, code in (("DECORATE", self.decorate), ("ZSCRIPT", self.zscript)):
            if code:
                lumps.append((name, _encode(code)))
        if self.textures:
            lumps += [("TX_START", b""), *self.textures.items(), ("TX_END", b"")]
        return lumps


def merge(several: Iterable[Resources]) -> Resources:
    """What several maps need together.

    Raises `ValueError` if they have different things with the same name.
    """
    different: list[Resources] = []
    for resources in several:
        if resources not in different:
            different.append(resources)
    for label, verb in (
        ("own", "define"),
        ("own_numbers", "define"),
        ("replacements", "replace"),
    ):
        taken = Counter(
            str(key).lower() for one in different for key in getattr(one.things, label)
        )
        for key, count in taken.items():
            if count > 1:
                raise ValueError(
                    f"several maps {verb} the actor {key}; let them share one Resources"
                )
    return Resources(
        "\n".join(one.decorate for one in different if one.decorate),
        _join("texture", [one.textures for one in different]),
        _join("lump", [one.lumps for one in different]),
        tuple(dict.fromkeys(wad for one in different for wad in one.wads)),
        zscript="\n".join(one.zscript for one in different if one.zscript),
    )


def _join(what: str, several: Iterable[Mapping[str, T]]) -> dict[str, T]:
    joined: dict[str, T] = {}
    for found in several:
        for name, content in found.items():
            if joined.setdefault(name, content) != content:
                raise ValueError(f"several maps have a different {what} {name}")
    return joined


def _find_textures(lumps: Iterable[tuple[str, bytes]]) -> Iterator[str]:
    """The names between the markers of textures and flats, and those in lists."""
    is_inside = False
    for name, content in lumps:
        if name in _MARKERS:
            is_inside = _MARKERS[name]
        elif is_inside:
            yield name
        elif name in ("TEXTURE1", "TEXTURE2"):
            [count] = struct.unpack_from("<i", content)
            for start in struct.unpack_from(f"<{count}i", content, 4):
                yield content[start : start + MAX_NAME].rstrip(b"\0").decode("ascii")


def _is_png(image: bytes) -> bool:
    """Whether it begins like an image, with a width and a height."""
    is_complete = len(image) >= _PNG_HEAD
    return is_complete and image.startswith(PNG) and image[12:16] == b"IHDR"


def _encode(content: bytes | str) -> bytes:
    return content.encode("utf-8") if isinstance(content, str) else content
