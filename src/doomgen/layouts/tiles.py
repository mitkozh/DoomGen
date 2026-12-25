"""Grids of tiles that fit together."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, NamedTuple

import networkx as nx
import numpy as np
from numpy.typing import NDArray

from doomgen.algorithms.randomness import stable_rng
from doomgen.algorithms.wave_function_collapse import DIRECTIONS, collapse
from doomgen.construction.areas import NewName, Point
from doomgen.construction.site import Site
from doomgen.engine.limits import Count, Length
from doomgen.layouts.copies import Prefab
from doomgen.layouts.joining import join_pieces
from doomgen.parts.base import Part
from doomgen.storage import InvalidValue, Storable

Cell = tuple[int, int]


@dataclass(frozen=True)
class Tile(Storable):
    """Parts around the point (0, 0) that fill one cell of a grid."""

    parts: tuple[Part, ...] = ()
    """There is only rock without any."""
    sides: tuple[str, str, str, str] = ("", "", "", "")
    """A label for the right, upper, left and lower side.

    Tiles fit if both have the same label where they meet. Players get from one to
    the other unless it is empty.
    """
    weight: float = field(default=1, kw_only=True)
    """How common it is compared to other tiles."""
    turns: bool = field(default=True, kw_only=True)
    """Whether it can also be turned by 90, 180 or 270 degrees."""
    at: Cell | None = field(default=None, kw_only=True)
    """The column and row of the only one, if there is always one at the same place."""

    def __post_init__(self) -> None:
        super().__post_init__()
        if self.weight <= 0:
            raise InvalidValue(("weight", "has to be more than 0"))


class _Turned(NamedTuple):
    tile: Tile
    angle: int

    @property
    def sides(self) -> tuple[str, ...]:
        quarters = self.angle // 90
        return tuple(self.tile.sides[side - quarters] for side in range(4))


@dataclass(frozen=True)
class WaveFunctionCollapse(Part):
    """Fills a grid with random tiles whose sides fit together.

    The areas of the tile in the first column and row start with `tile 0 0`, and
    `tile` stands for all. Tiles that players cannot reach from the others are left out.
    """

    tiles: tuple[Tile, ...]
    columns: Count
    rows: Count
    cell: Length = 512
    """Width and height of a tile."""
    at: Point = (0, 0)
    """The middle of the first tile."""
    name: NewName = field(default="tile", kw_only=True)
    tries: Count = field(default=50, kw_only=True)
    """How often it starts again after it got stuck."""

    def __post_init__(self) -> None:
        super().__post_init__()
        if not self.tiles:
            raise InvalidValue(("tiles", "needs at least one"))
        cells = [tile.at for tile in self.tiles if tile.at]
        for column, row in cells:
            if not (
                -self.columns <= column < self.columns and -self.rows <= row < self.rows
            ):
                raise InvalidValue(("tiles", f"({column}, {row}) is not in the grid"))
        if len({self._wrap(cell) for cell in cells}) < len(cells):
            raise InvalidValue(("tiles", "two of them are at the same place"))

    def expand(self, seed: int) -> Sequence[Part]:
        variants = [
            _Turned(tile, angle)
            for tile in self.tiles
            for angle in ((0, 90, 180, 270) if tile.turns else (0,))
        ]
        weights = [one.tile.weight / (4 if one.tile.turns else 1) for one in variants]
        possible, fits = self._possible(variants), _fits(variants)
        for attempt in range(self.tries):
            rng = stable_rng(seed, "tiles", self.name, attempt)
            found = collapse(possible, fits, np.array(weights), rng)
            if found is None:
                continue
            chosen = {
                (int(x), int(y)): variants[tile]
                for (x, y), tile in np.ndenumerate(found)
            }
            ways = self._connect(chosen)
            if ways is not None:
                return self._build(chosen, ways, seed)
        return (self,)

    def shape(self, site: Site) -> None:
        """Only a layout without a solution is still here."""
        hint = "Add tiles with other sides, or use fewer that have a fixed place."
        site.error(self, "found no tiles that fit together", hint)

    def _possible(self, variants: Sequence[_Turned]) -> NDArray[Any]:
        """Which tiles can be in each cell before any is picked."""
        sides = np.array([one.sides for one in variants]) != ""
        possible = np.ones((self.columns, self.rows, len(variants)), bool)
        for side, edge in enumerate(
            (possible[-1], possible[:, -1], possible[0], possible[:, 0])
        ):
            edge &= ~sides[:, side]
        places = [one.tile.at and self._wrap(one.tile.at) for one in variants]
        for cell in np.ndindex(self.columns, self.rows):
            only = cell if cell in places else None
            possible[cell] &= [place == only for place in places]
        return possible

    def _connect(self, chosen: dict[Cell, _Turned]) -> nx.Graph | None:
        """The largest group of connected tiles; None if one at a fixed place is not in it."""
        ways = nx.Graph()
        ways.add_nodes_from(cell for cell, one in chosen.items() if one.tile.parts)
        for (x, y), one in chosen.items():
            for side, (right, up) in zip(one.sides, DIRECTIONS, strict=True):
                if side:
                    ways.add_edge((x, y), (x + right, y + up))
        fixed = {cell for cell, one in chosen.items() if one.tile.at}
        groups = [group for group in nx.connected_components(ways) if fixed <= group]
        return ways.subgraph(max(groups, key=len)) if groups else None

    def _build(
        self, chosen: dict[Cell, _Turned], ways: nx.Graph, seed: int
    ) -> Sequence[Part]:
        placed = {
            (x, y): Prefab(
                f"{self.name} {x} {y}",
                chosen[x, y].tile.parts,
                (self.at[0] + x * self.cell, self.at[1] + y * self.cell),
                chosen[x, y].angle,
            ).expand(seed)
            for x, y in sorted(ways)
        }
        ends = sorted(tuple(sorted(way)) for way in ways.edges)
        pairs = [(placed[start], placed[end]) for start, end in ends]
        return join_pieces(self.name, placed.values(), pairs)

    def _wrap(self, cell: Cell) -> Cell:
        """Negative numbers count from the other end."""
        return cell[0] % self.columns, cell[1] % self.rows


def _fits(variants: Sequence[_Turned]) -> NDArray[Any]:
    """Which tiles can be next to each other in every direction."""
    sides = np.array([one.sides for one in variants])
    return np.stack(
        [sides[:, None, side] == sides[None, :, (side + 2) % 4] for side in range(4)]
    )
