"""Doom 2 thing type definitions (enemies, items, decorations)."""

from __future__ import annotations

import re
from enum import IntEnum, IntFlag

from doomgen.engine.decorate import Actor, ActorReader
from doomgen.engine.mapinfo import read_numbers
from doomgen.engine.source import without_comments
from doomgen.engine.tables import ACTORS, FLAGS, PLAYER, THINGS
from doomgen.problems import UnknownName


class ThingFlags(IntFlag):
    """When a thing appears and how it behaves, in every map format.

    Without any of `SINGLE`, `COOPERATIVE` and `DEATHMATCH`, it is in all games.
    """

    EASY = FLAGS["MTF_EASY"]
    MEDIUM = FLAGS["MTF_MEDIUM"]
    HARD = FLAGS["MTF_HARD"]
    AMBUSH = FLAGS["MTF_AMBUSH"]
    DORMANT = FLAGS["MTF_DORMANT"]
    SINGLE = FLAGS["MTF_SINGLE"]
    COOPERATIVE = FLAGS["MTF_COOPERATIVE"]
    DEATHMATCH = FLAGS["MTF_DEATHMATCH"]
    FRIENDLY = FLAGS["MTF_FRIENDLY"]


ALL_SKILLS = ThingFlags.EASY | ThingFlags.MEDIUM | ThingFlags.HARD
ALL_MODES = ThingFlags.SINGLE | ThingFlags.COOPERATIVE | ThingFlags.DEATHMATCH


def appears(flags: int, game: int) -> bool:
    """Whether the two sets of flags share a skill and a game mode."""
    modes = flags & ALL_MODES or ALL_MODES
    return bool(flags & game & ALL_SKILLS and modes & (game & ALL_MODES or ALL_MODES))


class ThingType(IntEnum):
    """Standard Doom 2 thing type IDs."""

    # Player starts
    PLAYER1_START = THINGS["Player1Start"]
    PLAYER2_START = THINGS["Player2Start"]
    PLAYER3_START = THINGS["Player3Start"]
    PLAYER4_START = THINGS["Player4Start"]
    PLAYER5_START = THINGS["Player5Start"]
    PLAYER6_START = THINGS["Player6Start"]
    PLAYER7_START = THINGS["Player7Start"]
    PLAYER8_START = THINGS["Player8Start"]
    DEATHMATCH_START = THINGS["DeathmatchStart"]

    # Enemies - Easy/Medium
    ZOMBIEMAN = THINGS["Zombieman"]
    SHOTGUN_GUY = THINGS["ShotgunGuy"]
    CHAINGUNNER = THINGS["ChaingunGuy"]
    IMP = THINGS["DoomImp"]
    DEMON = THINGS["Demon"]
    SPECTRE = THINGS["Spectre"]
    LOST_SOUL = THINGS["LostSoul"]

    # Enemies - Hard
    CACODEMON = THINGS["Cacodemon"]
    HELL_KNIGHT = THINGS["HellKnight"]
    BARON_OF_HELL = THINGS["BaronOfHell"]
    REVENANT = THINGS["Revenant"]
    MANCUBUS = THINGS["Fatso"]
    ARACHNOTRON = THINGS["Arachnotron"]
    PAIN_ELEMENTAL = THINGS["PainElemental"]
    ARCH_VILE = THINGS["Archvile"]

    # Bosses
    SPIDER_MASTERMIND = THINGS["SpiderMastermind"]
    CYBERDEMON = THINGS["Cyberdemon"]
    ICON_OF_SIN = THINGS["BossBrain"]
    MONSTER_SPAWNER = THINGS["BossEye"]

    # Weapons
    CHAINSAW = THINGS["Chainsaw"]
    SHOTGUN = THINGS["Shotgun"]
    SUPER_SHOTGUN = THINGS["SuperShotgun"]
    CHAINGUN = THINGS["Chaingun"]
    ROCKET_LAUNCHER = THINGS["RocketLauncher"]
    PLASMA_RIFLE = THINGS["PlasmaRifle"]
    BFG9000 = THINGS["BFG9000"]

    # Ammo - Small
    CLIP = THINGS["Clip"]
    SHELLS = THINGS["Shell"]
    ROCKET = THINGS["RocketAmmo"]
    CELL = THINGS["Cell"]

    # Ammo - Large
    BOX_OF_BULLETS = THINGS["ClipBox"]
    BOX_OF_SHELLS = THINGS["ShellBox"]
    BOX_OF_ROCKETS = THINGS["RocketBox"]
    ENERGY_CELL_PACK = THINGS["CellPack"]

    # Health
    STIMPACK = THINGS["Stimpack"]
    MEDIKIT = THINGS["Medikit"]
    HEALTH_BONUS = THINGS["HealthBonus"]
    SOULSPHERE = THINGS["Soulsphere"]
    MEGASPHERE = THINGS["Megasphere"]

    # Armor
    ARMOR_BONUS = THINGS["ArmorBonus"]
    GREEN_ARMOR = THINGS["GreenArmor"]
    BLUE_ARMOR = THINGS["BlueArmor"]

    # Powerups
    BERSERK = THINGS["Berserk"]
    INVULNERABILITY = THINGS["InvulnerabilitySphere"]
    PARTIAL_INVISIBILITY = THINGS["BlurSphere"]
    COMPUTER_MAP = THINGS["Allmap"]
    LIGHT_AMP_GOGGLES = THINGS["Infrared"]
    RADIATION_SUIT = THINGS["RadSuit"]

    # Keys
    BLUE_KEYCARD = THINGS["BlueCard"]
    YELLOW_KEYCARD = THINGS["YellowCard"]
    RED_KEYCARD = THINGS["RedCard"]
    BLUE_SKULL_KEY = THINGS["BlueSkull"]
    YELLOW_SKULL_KEY = THINGS["YellowSkull"]
    RED_SKULL_KEY = THINGS["RedSkull"]

    # Decorations - Small
    CANDLE = THINGS["Candlestick"]
    CANDELABRA = THINGS["Candelabra"]
    FLOOR_LAMP = THINGS["Column"]
    TECH_LAMP = THINGS["TechLamp"]
    TECH_LAMP2 = THINGS["TechLamp2"]
    TALL_GREEN_PILLAR = THINGS["TallGreenColumn"]
    SHORT_GREEN_PILLAR = THINGS["ShortGreenColumn"]
    TALL_RED_PILLAR = THINGS["TallRedColumn"]
    SHORT_RED_PILLAR = THINGS["ShortRedColumn"]

    # Decorations - Gore
    BLOODY_MESS = THINGS["GibbedMarine"]
    BLOODY_MESS2 = THINGS["GibbedMarineExtra"]
    DEAD_PLAYER = THINGS["DeadMarine"]
    DEAD_ZOMBIE = THINGS["DeadZombieMan"]
    DEAD_DEMON = THINGS["DeadDemon"]
    HANGING_VICTIM = THINGS["BloodyTwitch"]
    HANGING_PAIR = THINGS["Meat2"]
    HANGING_LEG = THINGS["Meat3"]

    # Teleport
    TELEPORT_LANDING = THINGS["TeleportDest"]

    # ZDoom/GZDoom special actors
    PATROL_POINT = THINGS["PatrolPoint"]  # Where monsters with a goal walk to.
    MAP_SPOT = THINGS["MapSpot"]  # Invisible spawn point used by ACS SpawnSpot.


# Convenience groupings
PLAYER_STARTS = tuple(ThingType[f"PLAYER{number}_START"] for number in range(1, 9))

EASY_ENEMIES = (
    ThingType.ZOMBIEMAN,
    ThingType.SHOTGUN_GUY,
    ThingType.IMP,
)

MEDIUM_ENEMIES = (
    ThingType.CHAINGUNNER,
    ThingType.DEMON,
    ThingType.SPECTRE,
    ThingType.LOST_SOUL,
)

HARD_ENEMIES = (
    ThingType.CACODEMON,
    ThingType.HELL_KNIGHT,
    ThingType.REVENANT,
    ThingType.MANCUBUS,
    ThingType.ARACHNOTRON,
)

BOSS_ENEMIES = (
    ThingType.BARON_OF_HELL,
    ThingType.PAIN_ELEMENTAL,
    ThingType.ARCH_VILE,
    ThingType.SPIDER_MASTERMIND,
    ThingType.CYBERDEMON,
)


_START_NAME = re.compile(r"Player\dStart|DeathmatchStart")


class ThingCatalog:
    """The kinds of things in a map: those of the engine and those in its files."""

    def __init__(self, decorate: str = "", zscript: str = "", mapinfo: str = ""):
        """Raises `ValueError` if an actor inherits from an unknown one."""
        reader = ActorReader(decorate, ACTORS, zscript)
        self.own = reader.actors()
        """The actors in the files by name."""
        self.own_numbers = dict(read_numbers(without_comments(mapinfo))) | {
            definition.number: definition.name
            for definition in reader.definitions.values()
            if definition.number is not None
        }
        """Their names by editor number, if they have one."""
        self._actors = {
            name.lower(): actor for name, actor in {**ACTORS, **self.own}.items()
        }
        self._names = {number: name for name, number in THINGS.items()}
        self._numbers = {name.lower(): number for name, number in THINGS.items()}
        for number, name in self.own_numbers.items():
            self._names[number] = name
            self._numbers[name.lower()] = number
        self.replacements = {
            definition.replaces.lower(): definition.name.lower()
            for definition in reader.definitions.values()
            if definition.replaces
        }
        """Which actor appears in place of another, by class name."""

    def number(self, kind: str | int) -> int:
        """Editor number for a `ThingType` name, class name, numeric string or number."""
        if isinstance(kind, bool) or not isinstance(kind, (str, int)):
            raise TypeError(f"Thing type must be int or str, got {type(kind).__name__}")
        if isinstance(kind, int) or kind.isdigit():
            return int(kind)
        if kind in ThingType.__members__:
            return ThingType[kind].value
        if kind.lower() in self._numbers:
            return self._numbers[kind.lower()]
        names = [*ThingType.__members__, *self._names.values()]
        raise UnknownName("kind of thing", kind, names)

    def has_number(self, number: int) -> bool:
        """Whether some kind of thing has this editor number."""
        return number in self._names

    def name(self, number: int) -> str:
        """The `ThingType` name of a number, or else its class name."""
        try:
            return ThingType(number).name
        except ValueError:
            return self._names.get(number, str(number))

    def find(self, kind: str | int) -> Actor:
        """What the engine creates for a kind, which may be a class without a number."""
        if isinstance(kind, str) and kind.lower() in self._actors:
            return self._actors[self._replace(kind)]
        return self.actor(self.number(kind))

    def actor(self, number: int) -> Actor:
        """What the engine creates for an editor number.

        Unknown ones and map markers count as something that players walk through.
        """
        name = self._names.get(number, str(number))
        if _START_NAME.fullmatch(name):
            return PLAYER
        found = self._actors.get(self._replace(name))
        return found or Actor(name, radius=PLAYER.radius)

    def _replace(self, name: str) -> str:
        """The class that appears in the end, as replacements may be replaced too."""
        name, seen = name.lower(), set[str]()
        while name in self.replacements and name not in seen:
            seen.add(name)
            name = self.replacements[name]
        return name


ENGINE_THINGS = ThingCatalog()
