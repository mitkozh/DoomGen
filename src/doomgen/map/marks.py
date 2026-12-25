"""Where on a map its problems are."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any, NamedTuple

import shapely
from shapely.geometry import LineString, Point
from shapely.geometry.base import BaseGeometry

from doomgen.construction.finished import FinishedSite
from doomgen.parts.base import Part
from doomgen.problems import Problem
from doomgen.storage import Role


class Mark(NamedTuple):
    """A problem with its place, which may be unknown."""

    problem: Problem
    place: BaseGeometry | None


def find_marks(site: FinishedSite) -> Iterator[Mark]:
    """All problems of a map."""
    for problem in site.problems:
        source = site.problems.source(problem)
        place = _locate(site, source) if isinstance(source, Part) else None
        yield Mark(problem, place)


def _locate(site: FinishedSite, part: Part) -> BaseGeometry | None:
    """The space that a part takes, or where it was meant to be if it has none."""
    regions = [
        site.plan.region(name) for name, owner in site.owners.items() if owner is part
    ]
    things = [Point(thing.x, thing.y) for thing in site.things if thing.owner is part]
    taken = [shape for shape in (*regions, *things) if not shape.is_empty]
    if found := taken or _wanted(site, part):
        return shapely.union_all(found)
    return None


def _wanted(site: FinishedSite, part: Part) -> list[BaseGeometry]:
    """The outlines and points of a part, or a line between the areas that it names."""
    values: dict[Role, list[Any]] = {role: [] for role in Role}

    def note(role: Role, value: Any) -> Any:
        if value is not None:
            values[role].append(value)
        return value

    part.changed(note)
    if given := [*values[Role.OUTLINE], *map(Point, values[Role.POINT])]:
        return given
    regions = [
        site.plan.region(name) for name in values[Role.NAME] if name in site.plan
    ]
    regions = [region for region in regions if not region.is_empty]
    if len(regions) < 2:
        return regions
    return [LineString([region.representative_point() for region in regions])]
