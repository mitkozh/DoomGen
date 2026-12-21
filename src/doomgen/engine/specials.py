"""Flags of lines and types of sectors."""

from enum import IntEnum, IntFlag

from doomgen.engine.tables import FLAGS, SECTOR_TYPES

_SECTOR_NUMBERS = {kind.name: number for number, kind in SECTOR_TYPES.items()}


class LinedefFlags(IntFlag):
    """What a line looks like and what it blocks.

    A map gets a format that has all of its flags. Doom and Boom format stop at
    `ALREADY_ON_MAP`, Hexen format at `BLOCK_EVERYTHING`, and UDMF has them all.
    """

    NONE = 0
    BLOCKING = FLAGS["ML_BLOCKING"]  # Blocks players and monsters
    BLOCK_MONSTERS = FLAGS["ML_BLOCKMONSTERS"]  # Blocks monsters only
    TWO_SIDED = FLAGS["ML_TWOSIDED"]  # Renders both sides
    UPPER_UNPEGGED = FLAGS["ML_DONTPEGTOP"]  # Upper texture starts at the ceiling
    # Middle texture ends at the floor, lower one starts at the ceiling
    LOWER_UNPEGGED = FLAGS["ML_DONTPEGBOTTOM"]
    SECRET = FLAGS["ML_SECRET"]  # Shows as solid on automap
    BLOCK_SOUND = FLAGS["ML_SOUNDBLOCK"]  # Blocks sound propagation
    NOT_ON_MAP = FLAGS["ML_DONTDRAW"]  # Hidden on automap
    ALREADY_ON_MAP = FLAGS["ML_MAPPED"]  # Always visible on automap
    BLOCK_PLAYERS = FLAGS["ML_BLOCK_PLAYERS"]  # Blocks players only
    BLOCK_EVERYTHING = FLAGS["ML_BLOCKEVERYTHING"]  # Also shots and use, but not sight
    BLOCK_FLOATERS = FLAGS["ML_BLOCK_FLOATERS"]  # Blocks flying monsters
    BLOCK_PROJECTILES = FLAGS["ML_BLOCKPROJECTILE"]
    BLOCK_HITSCAN = FLAGS["ML_BLOCKHITSCAN"]  # Blocks bullets
    BLOCK_USE = FLAGS["ML_BLOCKUSE"]  # Nothing behind it can be used
    BLOCK_SIGHT = FLAGS["ML_BLOCKSIGHT"]  # Monsters do not see through it
    RAILING = FLAGS["ML_RAILING"]  # Has to be jumped over
    FRONT_ONLY = FLAGS["ML_FIRSTSIDEONLY"]  # Only works from its front
    CHECK_SWITCH_RANGE = FLAGS["ML_CHECKSWITCHRANGE"]  # Out of reach if too high
    CLIP_MIDDLE = FLAGS["ML_CLIP_MIDTEX"]  # Middle texture ends at floor and ceiling
    WRAP_MIDDLE = FLAGS["ML_WRAP_MIDTEX"]  # Middle texture repeats upwards
    SOLID_MIDDLE = FLAGS["ML_3DMIDTEX"]  # Players can stand on the middle texture
    SHOOT_THROUGH_MIDDLE = FLAGS["ML_3DMIDTEX_IMPASS"]  # Solid, but not for shots
    ZONE_BOUNDARY = FLAGS["ML_ZONEBOUNDARY"]  # Sound sounds different behind it


class SlabKind(IntEnum):
    """What `Sector_Set3DFloor` puts into an area, its second argument."""

    SOLID = 1
    LIQUID = 2
    PASSABLE = 3


class SectorSpecial(IntEnum):
    """Sector special types (sector type field, not linedef)."""

    NORMAL = 0
    BLINK_RANDOM = _SECTOR_NUMBERS["dLight_Flicker"]
    BLINK_HALF_SEC = _SECTOR_NUMBERS["dLight_StrobeFast"]
    BLINK_1_SEC = _SECTOR_NUMBERS["dLight_StrobeSlow"]
    DAMAGE_20_AND_BLINK = _SECTOR_NUMBERS["dLight_Strobe_Hurt"]
    DAMAGE_10 = _SECTOR_NUMBERS["dDamage_Hellslime"]
    DAMAGE_5 = _SECTOR_NUMBERS["dDamage_Nukage"]
    OSCILLATE_LIGHT = _SECTOR_NUMBERS["dLight_Glow"]
    SECRET = _SECTOR_NUMBERS["SECRET_MASK"]
    DOOR_CLOSE_30_SEC = _SECTOR_NUMBERS["dSector_DoorCloseIn30"]
    DAMAGE_20_END = _SECTOR_NUMBERS["dDamage_End"]
    BLINK_SYNC_1_SEC = _SECTOR_NUMBERS["dLight_StrobeSlowSync"]
    BLINK_SYNC_HALF = _SECTOR_NUMBERS["dLight_StrobeFastSync"]
    DOOR_OPEN_5_MIN = _SECTOR_NUMBERS["dSector_DoorRaiseIn5Mins"]
    DAMAGE_20 = _SECTOR_NUMBERS["dDamage_SuperHellslime"]
    FLICKER = _SECTOR_NUMBERS["dLight_FireFlicker"]
