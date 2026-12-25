"""Building a map from ready-made pieces, such as tiles.

Pieces that lie side by side still have a wall between them. A passage opens it.
"""

from __future__ import annotations

import itertools
from collections.abc import Iterable, Iterator, Sequence
from typing import TypeAlias

from doomgen.defaults import PASSAGE_WIDTH
from doomgen.engine.limits import PLAYER_RADIUS
from doomgen.parts.area import Area, AreaGroup
from doomgen.parts.base import Part
from doomgen.parts.corridors import AutoPassage

Piece: TypeAlias = Sequence[Part]


def join_pieces(
    name: str, pieces: Iterable[Piece], pairs: Iterable[tuple[Piece, Piece]]
) -> list[Part]:
    """Open the walls between some pairs of pieces, and group all areas under a name."""
    parts = [*itertools.chain.from_iterable(pieces)]
    passages = [passage for pair in pairs for passage in _open_walls(*pair)]
    areas = tuple(area.name for area in _find_areas(parts))
    return [*parts, *passages, AreaGroup(name, areas)]


def _open_walls(parts: Piece, others: Piece) -> Iterator[AutoPassage]:
    """A passage wherever two areas touch along a wall that is wide enough."""
    for one in _find_areas(parts):
        for other in _find_areas(others):
            shared = one.outline.intersection(other.outline)
            if not shared.area and shared.length > 2 * PLAYER_RADIUS:
                width = min(PASSAGE_WIDTH, int(shared.length))
                yield AutoPassage(one.name, other.name, width)


def _find_areas(parts: Piece) -> list[Area]:
    return [part for part in parts if isinstance(part, Area)]
