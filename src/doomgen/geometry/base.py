"""Interface shared by all geometry engines."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from typing import ClassVar

from doomgen.defaults import DOOR_DEPTH
from doomgen.geometry.layout import PolygonLayout
from doomgen.geometry.routing import CorridorRoute
from doomgen.shapes import Region


class Geometry(ABC):
    """Decides the exact space that areas, corridors and doors occupy."""

    keeps_outlines: ClassVar[bool] = False
    """Whether areas get exactly the space they are requested with."""

    @abstractmethod
    def fit(
        self,
        outline: Region,
        fixed: Sequence[Region] = (),
        others: Sequence[Region] = (),
    ) -> Region:
        """The space that an area gets if `outline` is asked for.

        It ends where the `fixed` regions begin if `outline` borders them, and
        stays apart from all `others` that `outline` does not touch.
        """

    @abstractmethod
    def route(
        self, layout: PolygonLayout, start: str, end: str, width: float
    ) -> CorridorRoute | None:
        """Corridor between two separate areas, or None if there is no way through."""

    @abstractmethod
    def doorway(
        self,
        layout: PolygonLayout,
        start: str,
        end: str,
        width: float,
        depth: float = DOOR_DEPTH,
    ) -> Region | None:
        """Door region between two areas, or None if they do not touch.

        Engines that build with cells use whole ones instead of `depth`.
        """
