"""Parts that stand for many others, such as whole mazes."""

from doomgen.layouts.copies import Prefab
from doomgen.layouts.grid import Maze, RoomGrid
from doomgen.layouts.hub import HubAndSpokes
from doomgen.layouts.links import MISSION_RULES, Link, RewriteRule
from doomgen.layouts.mission import MissionGraph
from doomgen.layouts.rooms import RoomLayout, RoomPlan, Rooms
from doomgen.layouts.segments import Segment, SegmentChain
from doomgen.layouts.symmetric import Symmetric
from doomgen.layouts.tiles import Tile, WaveFunctionCollapse

__all__ = [
    "RoomLayout",
    "Rooms",
    "RoomPlan",
    "RoomGrid",
    "Maze",
    "HubAndSpokes",
    "MissionGraph",
    "Link",
    "RewriteRule",
    "MISSION_RULES",
    "WaveFunctionCollapse",
    "Tile",
    "SegmentChain",
    "Segment",
    "Symmetric",
    "Prefab",
]
