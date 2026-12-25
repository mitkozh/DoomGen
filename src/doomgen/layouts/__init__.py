"""Parts that stand for many others, such as whole mazes."""

from doomgen.layouts.grid import Maze, RoomGrid
from doomgen.layouts.hub import HubAndSpokes
from doomgen.layouts.rooms import RoomLayout, RoomPlan, Rooms

__all__ = [
    "RoomLayout",
    "Rooms",
    "RoomPlan",
    "RoomGrid",
    "Maze",
    "HubAndSpokes",
]
