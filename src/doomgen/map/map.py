"""Describing, checking and building a map."""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass, field, replace
from functools import cached_property
from pathlib import Path
from typing import Any

from doomgen import storage
from doomgen.algorithms import Noise, Partition, Sampling, SpanningTree
from doomgen.construction.assembler import MapAssembler
from doomgen.construction.checks import CHECKS
from doomgen.construction.finished import FinishedSite
from doomgen.construction.movement import Movement
from doomgen.construction.site import Site
from doomgen.engine.engines import Engine
from doomgen.engine.limits import LumpName
from doomgen.geometry.styles import Exact, GeometryStyle
from doomgen.map.built import BuiltMap, read_recipe
from doomgen.map.marks import find_marks
from doomgen.map.plan import MapPlan
from doomgen.parts.base import Part, expand_all, place_all
from doomgen.problems import Problem, report
from doomgen.shapes import Bounds
from doomgen.storage import Storable
from doomgen.wad.formats import MapFormat
from doomgen.wad.info import MapInfo
from doomgen.wad.resources import Resources


@dataclass(frozen=True)
class Map(Storable):
    """Parts plus the settings needed to build the same map again."""

    parts: tuple[Part, ...] = ()
    bounds: Bounds | None = field(default=None, kw_only=True)
    """Everything outside is cut off; by default, there is room for all areas."""
    geometry: GeometryStyle = field(default=Exact(), kw_only=True)
    seed: int = field(default=0, kw_only=True)
    format: MapFormat | None = field(default=None, kw_only=True)
    """Without one, the simplest that can store the map."""
    engine: Engine = field(default=Engine.VIZDOOM, kw_only=True)
    """What the map is played in; whatever it does not know is an error."""
    name: LumpName = field(default="MAP01", kw_only=True)
    info: MapInfo | None = field(default=None, kw_only=True)
    """Title, music and sky; those of the game by default."""
    resources: Resources = field(default=Resources(), kw_only=True)

    def problems(self) -> tuple[Problem, ...]:
        """All errors and warnings, without raising."""
        return self._problems

    def errors(self) -> tuple[Problem, ...]:
        """The problems for which `build` raises."""
        return tuple(problem for problem in self.problems() if problem.is_error)

    def culprits(self) -> list[object]:
        """What the errors are about, such as parts of the `expanded` map."""
        return [self._site.problems.source(error) for error in self.errors()]

    def plan(self) -> MapPlan:
        """Where everything is and how players get there, even if there are errors."""
        return self._plan

    def build(self) -> BuiltMap:
        """Raises `MapBuildError` on errors and issues a `MapWarning` per warning."""
        report(self.problems())
        assembly = MapAssembler(self._site).assemble()
        return BuiltMap(assembly.data, assembly.sector_indices, self.plan(), self)

    def expanded(self) -> Map:
        """The same map with the parts that layouts stand for, to change them."""
        return replace(self, parts=tuple(self._parts))

    def to_json(self) -> str:
        return storage.to_json(self)

    @classmethod
    def from_json(cls, text: str) -> Map:
        """Raises `InvalidValue`, which lists every mistake with its place."""
        loaded: Map = storage.from_json(text, cls)
        return loaded

    @classmethod
    def from_wad(cls, path: str | Path, name: str | None = None) -> Map:
        """The recipe that `BuiltMap.save` stored, by default of the first map.

        Raises `InvalidWad` if there is none.
        """
        return cls.from_json(read_recipe(path, name))

    @classmethod
    def json_schema(cls, parts: Collection[type[Storable]] = ()) -> dict[str, Any]:
        """What `from_json` reads, for language models and editors.

        With some kinds of `parts`, it is much shorter. Only these can be used then,
        without `extra` fields. The same goes for algorithms such as `Voronoi`.
        """
        if not parts:
            return storage.json_schema(cls)
        others = {*building_blocks().values()} - {*parts}
        return storage.json_schema(cls, without=others)

    def to_svg(self) -> str:
        """A picture of the map from above, with a mark for every problem."""
        self.problems()
        return self._plan.to_svg(find_marks(self._site))

    def _repr_svg_(self) -> str:
        """What notebooks show."""
        return self.to_svg()

    @cached_property
    def _parts(self) -> list[Part]:
        return expand_all(self.parts, self.seed)

    @cached_property
    def _site(self) -> FinishedSite:
        """The map with all parts in place."""
        site = Site(
            self.bounds,
            self.geometry,
            self.seed,
            self.format,
            self.resources,
            self.engine,
            self.info,
            self.name,
        )
        place_all(self._parts, site)
        return FinishedSite(site)

    @cached_property
    def _movement(self) -> Movement:
        return Movement(self._site)

    @cached_property
    def _plan(self) -> MapPlan:
        return MapPlan(self._site, self._movement)

    @cached_property
    def _problems(self) -> tuple[Problem, ...]:
        for check in CHECKS:
            check.run(self._site, self._movement)
        for part in self._parts:
            part.check(self._site, self._movement)
        return tuple(self._site.problems)


def building_blocks() -> dict[str, type[Storable]]:
    """All kinds of parts and algorithms by name."""
    kinds = Part, GeometryStyle, Partition, SpanningTree, Noise, Sampling
    return {found.__name__: found for kind in kinds for found in kind.choices()}
