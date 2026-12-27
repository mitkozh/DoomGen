"""What fits into a map and what players can do."""

import math
from typing import Annotated, TypeAlias

from doomgen.engine.tables import LIMITS, PLAYER
from doomgen.storage import AtLeast, Between, Matches

# Maps store coordinates as signed 16-bit integers.
MAP_MIN_COORD = -(2**15)
MAP_MAX_COORD = 2**15 - 1

MAX_LINE_LENGTH = MAP_MAX_COORD
"""ZDBSP cannot build nodes for maps with longer lines."""

PLAYER_RADIUS = PLAYER.radius
PLAYER_HEIGHT = PLAYER.height
MAX_STEP_HEIGHT = PLAYER.step_height

FLAT_SIZE = 64
"""Units after which floor textures repeat, starting at the origin."""
ANGLES_IN_CIRCLE = 256
"""How actions count angles."""

TICS_PER_SECOND = LIMITS["TICRATE"]
"""How often the engine moves everything in a second."""

STEEPEST_SLOPE = math.sqrt((2 ** LIMITS["FRACBITS"] / LIMITS["STEEPSLOPE"]) ** 2 - 1)
"""Rise per unit of length on which players just do not slide down."""

Height: TypeAlias = Annotated[int, Between(MAP_MIN_COORD, MAP_MAX_COORD)]
Length: TypeAlias = Annotated[int, Between(1, MAP_MAX_COORD)]
Distance: TypeAlias = Annotated[float, AtLeast(0)]
Share: TypeAlias = Annotated[float, Between(0, 1)]
Factor: TypeAlias = Annotated[float, AtLeast(0)]
Count: TypeAlias = Annotated[int, AtLeast(1)]
Number: TypeAlias = Annotated[int, AtLeast(0)]
MAX_LIGHT = 255
LightLevel: TypeAlias = Annotated[int, Between(0, MAX_LIGHT)]
Opacity: TypeAlias = Annotated[int, Between(0, 255)]
LumpName: TypeAlias = Annotated[
    str, Matches(r"[A-Z0-9_\[\]\\^-]{1,8}", "a name of up to 8 capitals and digits")
]
"""What WAD files can call their content."""

NUMBERED_MAP = r"E\dM\d|MAP\d\d"
"""The names that every engine knows, by episode and map or by map alone."""
