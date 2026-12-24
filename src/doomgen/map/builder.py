"""Putting a map together one part at a time."""

from __future__ import annotations

from dataclasses import replace
from typing import TypedDict, Unpack

from doomgen.engine.engines import Engine
from doomgen.geometry.styles import GeometryStyle
from doomgen.map.built import BuiltMap
from doomgen.map.map import Map
from doomgen.map.plan import MapPlan
from doomgen.parts.base import Part
from doomgen.problems import Problem
from doomgen.shapes import Bounds
from doomgen.wad.formats import MapFormat
from doomgen.wad.info import MapInfo
from doomgen.wad.resources import Resources


class MapSettings(TypedDict, total=False):
    """What a `Map` takes besides its parts."""

    bounds: Bounds | None
    geometry: GeometryStyle
    seed: int
    format: MapFormat | None
    engine: Engine
    name: str
    info: MapInfo | None
    resources: Resources


class ProceduralMapBuilder:
    """Collects parts, which may depend on what earlier ones look like.

    After you add a part, `plan`, `problems` and `build` work out the whole map again.
    It is faster to add many parts at once and then ask for the plan.
    """

    def __init__(self, **settings: Unpack[MapSettings]):
        """Takes the settings of a `Map`."""
        self._map = Map(**settings)

    def add(self, *parts: Part) -> None:
        self._map = replace(self._map, parts=(*self._map.parts, *parts))

    def map(self) -> Map:
        """The map with all parts so far."""
        return self._map

    def plan(self) -> MapPlan:
        """Where the parts so far are."""
        return self._map.plan()

    def problems(self) -> tuple[Problem, ...]:
        return self._map.problems()

    def build(self) -> BuiltMap:
        """The finished map. Raises `MapBuildError` on errors, as `Map.build` does."""
        return self._map.build()
