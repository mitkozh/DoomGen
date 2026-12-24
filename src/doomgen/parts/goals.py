"""What has to be possible on a map."""

from __future__ import annotations

from dataclasses import dataclass

from doomgen.construction.areas import Name, Tag
from doomgen.construction.finished import FinishedSite
from doomgen.construction.movement import Movement
from doomgen.parts.base import Part


@dataclass(frozen=True)
class Reaches(Part):
    """States that a player gets to an area, or that this is not `possible`."""

    start: Tag
    """The kind of the player start, such as `PLAYER1_START`, or its `tid`."""
    area: Name
    possible: bool = True

    def check(self, site: FinishedSite, movement: Movement) -> None:
        if not site.has_space(self, self.area):
            return
        player = movement.find_player(self.start)
        if player is None:
            site.error(self, "nobody starts there")
        elif self.possible and self.area not in player.areas:
            site.error(self, "the player cannot get there")
        elif not self.possible and self.area in player.areas:
            site.error(self, "the player can get there")

    def __str__(self) -> str:
        return f"Reaches {self.start} {self.area}"
