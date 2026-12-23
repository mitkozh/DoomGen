"""Works out the final shapes of a few areas without going through the whole map.

Areas can overlap, so the shape of one depends on the others around it. Doing this for
all areas takes long on a large map, so only those nearby are looked at.
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray

from doomgen.geometry.arrangement import AreaShape, Arrangement
from doomgen.shapes import Region


@dataclass(frozen=True)
class _Neighbourhood:
    """The final shapes of some areas and of those around them.

    Only the shapes of `areas` are right, because others may lack a neighbour.
    """

    areas: frozenset[str]
    arrangement: Arrangement
    boxes: NDArray[Any]


class Neighbourhoods:
    """Works out areas together with their neighbours, and remembers the results."""

    def __init__(self) -> None:
        self._shapes: list[AreaShape] = []
        self._boxes = np.empty((0, 4))
        self._known: list[_Neighbourhood] = []

    def add(self, shape: AreaShape) -> None:
        """Add a shape, and forget the results that it may change."""
        box = np.array([shape.polygon.bounds])
        self._shapes.append(shape)
        self._boxes = np.vstack([self._boxes, box])
        self._known = [
            known
            for known in self._known
            if shape.area_id not in known.areas
            and not _touching(known.boxes, box).any()
        ]

    def areas_near(self, region: Region) -> set[str]:
        """The areas that may overlap `region`, going by their bounding boxes."""
        if region.is_empty:
            return set()
        return self._names(_touching(self._boxes, np.array([region.bounds]))[:, 0])

    def around(self, areas: Collection[str]) -> Arrangement:
        """The final shapes of these areas and of those around them."""
        for known in reversed(self._known):
            if known.areas.issuperset(areas):
                return known.arrangement
        near = self._grow(frozenset(areas))
        # Tiny leftovers go to the neighbour with the longest border, and to know
        # that border, the neighbours of the neighbours are needed as well.
        wider = self._grow(self._grow(near))
        chosen = [
            number
            for number, shape in enumerate(self._shapes)
            if shape.area_id is None or shape.area_id in wider
        ]
        found = Arrangement([self._shapes[number] for number in chosen])
        self._known.append(_Neighbourhood(near, found, self._boxes[chosen]))
        return found

    def _grow(self, areas: frozenset[str]) -> frozenset[str]:
        """The same areas and their direct neighbours."""
        inside = [shape.area_id in areas for shape in self._shapes]
        others = self._boxes[inside]
        return areas | self._names(np.any(_touching(self._boxes, others), axis=1))

    def _names(self, chosen: NDArray[Any]) -> set[str]:
        names = {self._shapes[number].area_id for number in np.flatnonzero(chosen)}
        return {name for name in names if name is not None}


def _touching(boxes: NDArray[Any], others: NDArray[Any]) -> NDArray[Any]:
    """A table of which `boxes` touch which `others`."""
    start_before_end = boxes[:, None, :2] <= others[None, :, 2:]
    end_after_start = boxes[:, None, 2:] >= others[None, :, :2]
    is_touching: NDArray[Any] = np.all(start_before_end & end_after_start, axis=2)
    return is_touching
