"""Works out which area gets which space when their outlines overlap.

All outlines together cut the map into faces, and every face goes to one area. The
shapes take their faces in the order in which they were added. With `claim_void`, a
shape only takes what is still free, and with `overwrite`, it takes everything. The
lines between faces of different areas become the lines of the map.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
import shapely
from numpy.typing import NDArray
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union
from shapely.strtree import STRtree

from doomgen.shapes import XY, Region, polygonal

# Smaller leftovers are merged into a neighbour.
MIN_SECTOR_AREA = 64

AreaMode = Literal["claim_void", "overwrite"]
Segment = tuple[XY, XY]


@dataclass(frozen=True)
class Edge:
    """A straight piece of the border of an area.

    `front` lies on the right-hand side of `line`; `back` is None if there is
    no area on the other side.
    """

    line: LineString
    front: str
    back: str | None


@dataclass(frozen=True)
class AreaShape:
    """Space for an area, or for none if `area_id` is None."""

    area_id: str | None
    polygon: Region
    mode: AreaMode


class Arrangement:
    """The final shapes of all areas, and the borders between them."""

    def __init__(self, shapes: Sequence[AreaShape]):
        self._faces = _cut_into_faces([shape.polygon for shape in shapes])
        self._tree = STRtree(self._faces)
        self._owners = _pick_owners(self._faces, shapes)
        sides = _FaceSides(self._faces)
        self._absorb_slivers(sides)
        self.regions = self._merge_faces()
        self.borders = self._find_borders(sides)

    def owner_at(self, x: float, y: float) -> str | None:
        faces = self._tree.query(shapely.Point(x, y), predicate="covered_by")
        return self._owners[min(faces)] if len(faces) else None

    def _absorb_slivers(self, sides: _FaceSides) -> None:
        """Give tiny faces to the neighbour with which they share the longest border."""
        for face in np.flatnonzero(shapely.area(self._faces) < MIN_SECTOR_AREA):
            if self._owners[face] is None:
                continue
            shared: defaultdict[str | None, float] = defaultdict(float)
            for neighbour, length in sides.neighbours(int(face)):
                if self._owners[neighbour] != self._owners[face]:
                    shared[self._owners[neighbour]] += length
            if shared:
                self._owners[face] = max(shared, key=shared.__getitem__)

    def _merge_faces(self) -> dict[str, Region]:
        """The space of every area that has any."""
        faces_of: defaultdict[str, list[Polygon]] = defaultdict(list)
        for face, owner in zip(self._faces, self._owners, strict=True):
            if owner is not None:
                faces_of[owner].append(face)
        return {
            owner: polygonal(unary_union(faces)) for owner, faces in faces_of.items()
        }

    def _find_borders(
        self, sides: _FaceSides
    ) -> dict[tuple[str, str | None], list[Segment]]:
        """Segments between owners, with the first one of the pair on the right.

        The first one is an area and comes first in the alphabet.
        """
        borders: defaultdict[tuple[str, str | None], list[Segment]] = defaultdict(list)
        for start, end, left_face, right_face in sides.segments():
            left = self._owners[left_face]
            right = None if right_face is None else self._owners[right_face]
            if left == right:
                continue
            if left is not None and (right is None or left < right):
                borders[left, right].append((end, start))
            elif right is not None:
                borders[right, left].append((start, end))
        return dict(borders)


class _FaceSides:
    """The sides of all faces, each with the face on its left."""

    def __init__(self, faces: NDArray[Any]):
        rings, face_of_ring = shapely.get_rings(faces, return_index=True)
        points, ring_of_point = shapely.get_coordinates(rings, return_index=True)
        corners, corner_of_point = np.unique(
            np.round(points, 6), axis=0, return_inverse=True
        )
        corner_of_point = corner_of_point.reshape(-1)
        starts, ends = corner_of_point[:-1], corner_of_point[1:]
        is_side = (ring_of_point[:-1] == ring_of_point[1:]) & (starts != ends)

        self._corners = corners
        self._starts, self._ends = starts[is_side], ends[is_side]
        self._faces = face_of_ring[ring_of_point[:-1][is_side]]
        self._opposite = self._find_opposite_sides()

    def neighbours(self, face: int) -> list[tuple[int, float]]:
        """The faces next to `face`, with the length of every shared side."""
        sides = np.flatnonzero((self._faces == face) & (self._opposite >= 0))
        lengths = np.linalg.norm(
            self._corners[self._starts[sides]] - self._corners[self._ends[sides]],
            axis=1,
        )
        return list(
            zip(
                self._faces[self._opposite[sides]].tolist(),
                lengths.tolist(),
                strict=True,
            )
        )

    def segments(self) -> list[tuple[XY, XY, int, int | None]]:
        """Start, end, left face and right face of every line, each line once."""
        numbers = np.arange(len(self._starts))
        is_first = (self._opposite < 0) | (numbers < self._opposite)
        return [
            (
                tuple(start),
                tuple(end),
                left,
                None if opposite < 0 else int(self._faces[opposite]),
            )
            for start, end, left, opposite in zip(
                self._corners[self._starts[is_first]].tolist(),
                self._corners[self._ends[is_first]].tolist(),
                self._faces[is_first].tolist(),
                self._opposite[is_first].tolist(),
                strict=True,
            )
        ]

    def _find_opposite_sides(self) -> NDArray[Any]:
        """For every side, the number of the same line in the other direction, or -1."""
        forward = self._starts * len(self._corners) + self._ends
        backward = self._ends * len(self._corners) + self._starts
        opposite: NDArray[Any] = np.full(len(forward), -1)
        _, sides, others = np.intersect1d(
            forward, backward, assume_unique=True, return_indices=True
        )
        opposite[others] = sides
        return opposite


def _cut_into_faces(regions: Sequence[Region]) -> NDArray[Any]:
    """The pieces into which all outlines together cut the map, counterclockwise.

    Their order only depends on where they are, not on the version of GEOS.
    """
    lines = shapely.union_all(
        shapely.get_rings(shapely.get_parts(regions)), grid_size=1
    )
    faces = shapely.get_parts(shapely.polygonize([lines]))
    faces = shapely.normalize(faces[shapely.area(faces) > 1e-9])
    faces = faces[np.argsort(shapely.to_wkb(faces))]
    ccw: NDArray[Any] = shapely.orient_polygons(faces, exterior_cw=False)
    return ccw


def _pick_owners(faces: NDArray[Any], shapes: Sequence[AreaShape]) -> list[str | None]:
    """The area that gets each face, or None for solid rock."""
    owners: list[str | None] = [None] * len(faces)
    tree = STRtree([shape.polygon for shape in shapes])
    pairs = tree.query(shapely.point_on_surface(faces), predicate="within")
    for face, number in sorted(pairs.T.tolist()):
        shape = shapes[number]
        if shape.mode == "overwrite" or owners[face] is None:
            owners[face] = shape.area_id
    return owners
