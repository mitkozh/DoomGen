"""Pictures of maps as SVG."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping, Sequence
from html import escape
from typing import Any

import shapely
from shapely.geometry import box
from shapely.geometry.base import BaseGeometry

from doomgen.map.marks import Mark
from doomgen.problems import Problem

MARGIN = 32
THING_SIZE = 12
LABEL_SIZE = 24
LINE_HEIGHT = 32
DANGER = "#d9583b"
CLOSED = "#8a6d3b"
"""Doors and solid blocks."""
COLORS = {
    "Start": "#2f9e44",
    "Key": "#f08c00",
    "Monster": "#9c36b5",
}
"""Fill of things by their group."""
OTHER = "#1971c2"
ERROR = "#e03131"
WARNING = "#e8590c"


def draw(
    description: Mapping[str, Any],
    walls: Iterable[BaseGeometry],
    marks: Iterable[Mark] = (),
) -> str:
    """A picture of a described map; pointing at something shows its name.

    The problems of the `marks` are listed below.
    """
    marks = tuple(marks)
    left, bottom, right, top = shapely.total_bounds(
        [box(*description["bounds"]), *(mark.place for mark in marks if mark.place)]
    ).tolist()
    width, height = right - left + 2 * MARGIN, top - bottom + 2 * MARGIN
    height += LINE_HEIGHT * len(marks)
    return "\n".join(
        [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{left - MARGIN:g} '
            f'{-top - MARGIN:g} {width:g} {height:g}" font-family="sans-serif">',
            *_draw_areas(description["areas"]),
            *_draw_walls(walls),
            *_draw_things(description["things"]),
            *_draw_labels(description["areas"]),
            *_draw_marks(marks),
            *_list_problems(marks, left, MARGIN - bottom),
            "</svg>",
        ]
    )


def _draw_areas(areas: Mapping[str, Any]) -> Iterator[str]:
    floors = [area["floors"][0] for area in areas.values()]
    for name, area in areas.items():
        rings = [ring for polygon in area["polygons"] for ring in polygon]
        path = " ".join(f"M{' '.join(map(_point, ring))}Z" for ring in rings)
        yield (
            f'<path d="{path}" fill="{_fill(area, min(floors), max(floors))}" '
            f'fill-rule="evenodd" stroke="#8885">'
            f"<title>{escape(name)}</title></path>"
        )


def _fill(area: Mapping[str, Any], lowest: int, highest: int) -> str:
    """The higher the floor, the lighter it is."""
    if area["damage"] > 0:
        return DANGER
    floor = area["floors"][0]
    if area["ceiling"] <= floor:
        return CLOSED
    share = (floor - lowest) / (highest - lowest) if highest > lowest else 1
    return f"hsl(210 15% {65 + 30 * share:.0f}%)"


def _draw_walls(walls: Iterable[BaseGeometry]) -> Iterator[str]:
    lines = [line for line in shapely.get_parts([*walls]) if not line.is_empty]
    path = " ".join(f"M{' '.join(map(_point, line.coords))}" for line in lines)
    yield f'<path d="{path}" fill="none" stroke="#222" stroke-width="6"/>'


def _draw_things(things: list[Mapping[str, Any]]) -> Iterator[str]:
    for thing in things:
        x, y = thing["position"]
        color = COLORS.get(thing["group"], OTHER)
        yield (
            f'<circle cx="{x}" cy="{-y}" r="{THING_SIZE}" fill="{color}">'
            f"<title>{escape(thing['kind'])}</title></circle>"
        )


def _draw_labels(areas: Mapping[str, Any]) -> Iterator[str]:
    """Names of the areas that are large enough for them."""
    for name, area in areas.items():
        x, y = area["center"]
        if area["size"] >= (LABEL_SIZE * len(name)) ** 2 / 2:
            yield (
                f'<text x="{x}" y="{-y}" font-size="{LABEL_SIZE}" '
                f'text-anchor="middle">{escape(name)}</text>'
            )


def _draw_marks(marks: Iterable[Mark]) -> Iterator[str]:
    """Outlines around everything that has a problem."""
    for problem, place in marks:
        if place is None:
            continue
        around = shapely.get_parts(place.buffer(THING_SIZE))
        rings = [
            ring for shape in around for ring in (shape.exterior, *shape.interiors)
        ]
        path = " ".join(f"M{' '.join(map(_point, ring.coords))}Z" for ring in rings)
        yield (
            f'<path d="{path}" fill="none" stroke="{_color(problem)}" '
            f'stroke-width="{THING_SIZE / 2:g}" stroke-dasharray="{THING_SIZE}">'
            f"<title>{escape(str(problem))}</title></path>"
        )


def _list_problems(marks: Iterable[Mark], x: float, y: float) -> Iterator[str]:
    for number, (problem, _) in enumerate(marks, 1):
        yield (
            f'<text x="{x:g}" y="{y + number * LINE_HEIGHT:g}" '
            f'font-size="{LABEL_SIZE}" fill="{_color(problem)}">'
            f"{escape(str(problem))}</text>"
        )


def _color(problem: Problem) -> str:
    return ERROR if problem.is_error else WARNING


def _point(point: Sequence[float]) -> str:
    """The point in SVG, where y goes down."""
    return f"{point[0]:g},{-point[1]:g}"
