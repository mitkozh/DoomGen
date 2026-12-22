"""What several tests need."""

from __future__ import annotations

import struct
from collections.abc import Mapping
from pathlib import Path

from numpy.typing import ArrayLike
from scipy.spatial.distance import pdist

from doomgen.tools.acc import Acc
from doomgen.tools.zdbsp import Zdbsp
from doomgen.wad.file import WadFile


def zdbsp_runs() -> bool:
    return Zdbsp().is_available


def acc_runs() -> bool:
    return Acc().is_available


def smallest_distance(points: ArrayLike) -> float:
    """Distance between the two closest points."""
    return float(pdist(points).min())


def make_wad(*parts: Mapping[str, bytes]) -> bytes:
    """A WAD with the lumps of all `parts`, by name."""
    body, directory = b"", b""
    lumps = [lump for part in parts for lump in part.items()]
    for name, content in lumps:
        directory += struct.pack("<ii8s", 12 + len(body), len(content), name.encode())
        body += content
    return struct.pack("<4sii", b"PWAD", len(lumps), 12 + len(body)) + body + directory


def map_lumps(wad_path: str | Path) -> list[str]:
    """Lump names of MAP01 in a built WAD."""
    return list(WadFile.read(wad_path).maps["MAP01"])
