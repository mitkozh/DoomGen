"""Everything a `Map` can be made of. Subclass `Part` to add more."""

from doomgen.construction.areas import Style
from doomgen.parts.area import Area, AreaGroup, Void
from doomgen.parts.base import Group, Named, Part
from doomgen.parts.blocks import MovingWall, SwingingDoor, WhenBlocked
from doomgen.parts.bridges import Bridge
from doomgen.parts.corridors import AutoPassage, Corridor, Ramp, Stairs
from doomgen.parts.details import Balcony, Columns, Inset
from doomgen.parts.doorways import Door, Doorway, Lift, Window
from doomgen.parts.encounters import Encounters, EnoughAmmo
from doomgen.parts.fixtures import Exit, Fixture, Switch
from doomgen.parts.goals import Reaches
from doomgen.parts.keys import Key
from doomgen.parts.obstacles import Obstacles
from doomgen.parts.passages import Connector, Grate, Opening, Openings, Passage
from doomgen.parts.patrols import Patrol
from doomgen.parts.pieces import Conveyor, Crusher, Water
from doomgen.parts.room_details import RoomDetails
from doomgen.parts.scripts import Script, ScriptCode, ScriptVariable
from doomgen.parts.shafts import Elevator, Shaft
from doomgen.parts.skies import Skybox
from doomgen.parts.teleporters import Teleporter
from doomgen.parts.terrain import Terrain
from doomgen.parts.themes import CAVES, HELL, TECH_BASE, Theme, ThemeRegions
from doomgen.parts.things import ScatteredThings, SpawnSpots, Thing
from doomgen.parts.walls import Horizon, Mirror, Wall
from doomgen.parts.zones import Tripwire, Zone

__all__ = [
    "Part",
    "Group",
    "Named",
    "Area",
    "AreaGroup",
    "Void",
    "Style",
    "Theme",
    "ThemeRegions",
    "Inset",
    "Columns",
    "Balcony",
    "RoomDetails",
    "TECH_BASE",
    "HELL",
    "CAVES",
    "Passage",
    "MovingWall",
    "SwingingDoor",
    "WhenBlocked",
    "Wall",
    "Mirror",
    "Horizon",
    "Skybox",
    "SpawnSpots",
    "Tripwire",
    "Zone",
    "Reaches",
    "Encounters",
    "EnoughAmmo",
    "Opening",
    "Openings",
    "AutoPassage",
    "Connector",
    "Doorway",
    "Door",
    "Window",
    "Grate",
    "Lift",
    "Corridor",
    "Stairs",
    "Ramp",
    "Bridge",
    "Water",
    "Crusher",
    "Conveyor",
    "Teleporter",
    "Shaft",
    "Elevator",
    "Obstacles",
    "Terrain",
    "Fixture",
    "Exit",
    "Switch",
    "Thing",
    "ScatteredThings",
    "Patrol",
    "Key",
    "Script",
    "ScriptVariable",
    "ScriptCode",
]
