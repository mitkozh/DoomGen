"""Doom maps from code: describe the parts, and get a checked, playable WAD."""

__version__ = "0.2.0"

from doomgen.algorithms import (
    BSP,
    AldousBroder,
    DartThrowing,
    DiamondSquare,
    Grid,
    GrowingTree,
    Halton,
    HuntAndKill,
    Kruskal,
    LloydRelaxation,
    MarkovChain,
    MinimumSpanningTree,
    PerlinNoise,
    PoissonDisk,
    Prim,
    RandomRooms,
    RecursiveBacktracker,
    RecursiveDivision,
    SimplexNoise,
    UniformRandom,
    Wilson,
    WorleyNoise,
    evolve,
    map_elites,
)
from doomgen.construction.areas import Damage, Style
from doomgen.construction.motions import Heights
from doomgen.engine.actions import Action, Activation, Trigger
from doomgen.engine.engines import Engine
from doomgen.engine.locks import Lock
from doomgen.engine.names import actors, textures
from doomgen.engine.specials import LinedefFlags, SectorSpecial
from doomgen.engine.things import (
    BOSS_ENEMIES,
    EASY_ENEMIES,
    HARD_ENEMIES,
    MEDIUM_ENEMIES,
    ThingFlags,
    ThingType,
)
from doomgen.geometry.carved_styles import (
    CellularAutomaton,
    DiffusionLimitedAggregation,
    DrunkardsWalk,
    LSystem,
    MidpointDisplacement,
    NoiseThreshold,
)
from doomgen.geometry.styles import CutCorners, Exact, Voronoi
from doomgen.problems import MapBuildError, MapWarning, Problem
from doomgen.scripts.acs import ScriptType, VariableScope
from doomgen.shapes import (
    as_polygon,
    circle,
    next_to,
    rect,
    regular_polygon,
    ring,
)
from doomgen.storage import InvalidValue
from doomgen.wad import BOOM, DOOM, HEXEN, UDMF, MapInfo, Resources, read_map

__all__ = [
    "read_map",
    "textures",
    "actors",
    "Resources",
    "MapInfo",
    "Style",
    "Damage",
    "ScriptType",
    "VariableScope",
    "Heights",
    "Action",
    "Activation",
    "Trigger",
    "Lock",
    "Engine",
    "ThingType",
    "ThingFlags",
    "LinedefFlags",
    "SectorSpecial",
    "EASY_ENEMIES",
    "MEDIUM_ENEMIES",
    "HARD_ENEMIES",
    "BOSS_ENEMIES",
    "Exact",
    "CutCorners",
    "Voronoi",
    "CellularAutomaton",
    "DiffusionLimitedAggregation",
    "DrunkardsWalk",
    "LSystem",
    "MidpointDisplacement",
    "NoiseThreshold",
    "BSP",
    "AldousBroder",
    "DartThrowing",
    "DiamondSquare",
    "Grid",
    "GrowingTree",
    "Halton",
    "HuntAndKill",
    "Kruskal",
    "LloydRelaxation",
    "MarkovChain",
    "MinimumSpanningTree",
    "PerlinNoise",
    "PoissonDisk",
    "Prim",
    "RandomRooms",
    "RecursiveBacktracker",
    "RecursiveDivision",
    "SimplexNoise",
    "UniformRandom",
    "Wilson",
    "WorleyNoise",
    "evolve",
    "map_elites",
    "rect",
    "next_to",
    "circle",
    "ring",
    "regular_polygon",
    "as_polygon",
    "DOOM",
    "BOOM",
    "HEXEN",
    "UDMF",
    "Problem",
    "MapBuildError",
    "InvalidValue",
    "MapWarning",
]
