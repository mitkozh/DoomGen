"""Rooms of the same size in rows and columns."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from doomgen.algorithms.mazes import RecursiveBacktracker, SpanningTree
from doomgen.construction.areas import Point
from doomgen.engine.limits import Count, Length
from doomgen.layouts.rooms import RoomLayout, RoomPlan
from doomgen.shapes import XY, rect


@dataclass(frozen=True)
class RoomGrid(RoomLayout):
    """A grid of rooms that are joined with all their neighbours.

    The room in the first column and row is `room 0 0`, at the lower left.
    """

    columns: Count
    rows: Count
    cell: Length = 256
    """Width and height of a room."""
    at: Point = (0, 0)
    """The middle of the first room."""

    @property
    def rooms(self) -> tuple[str, ...]:
        """The names of all rooms, column by column."""
        return tuple(
            self.room(column, row)
            for column in range(self.columns)
            for row in range(self.rows)
        )

    def room(self, column: int, row: int) -> str:
        """The name of a room; negative numbers count from the other end."""
        return f"{self.name} {column % self.columns} {row % self.rows}"

    def center(self, column: int, row: int) -> XY:
        """The middle of a room; negative numbers count from the other end."""
        distance = self.cell + self.gap
        return (
            self.at[0] + column % self.columns * distance,
            self.at[1] + row % self.rows * distance,
        )

    def plan(self, rng: np.random.Generator) -> RoomPlan:
        cells = [(x, y) for x in range(self.columns) for y in range(self.rows)]
        outlines = {
            self.room(*cell): rect(*self.center(*cell), self.cell, self.cell)
            for cell in cells
        }
        neighbours = [
            (self.room(x, y), self.room(*other))
            for x, y in cells
            for other in ((x + 1, y), (x, y + 1))
            if other in cells
        ]
        return RoomPlan(outlines, neighbours, neighbours)


@dataclass(frozen=True)
class Maze(RoomGrid):
    """A grid of rooms with a single way between any two of them.

    With `loops`, there are more.
    """

    links: SpanningTree | None = field(default=RecursiveBacktracker(), kw_only=True)
    """The maze algorithm, which decides how the ways look."""
