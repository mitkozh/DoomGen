"""Generate the engine tables of DoomGen from published sources and Freedoom.

Usage:
    python scripts/extract_engine_data.py [--check]

With `--check`, nothing is written and outdated tables are reported.
"""

from __future__ import annotations

import argparse
import csv
import io
import re
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import astuple
from itertools import chain
from operator import floordiv, mul, or_
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple
from urllib.request import urlopen
from zipfile import ZipFile

from omg import WAD, WadIO
from omg.txdef import Textures

from doomgen.engine.decorate import ActorReader
from doomgen.engine.mapinfo import read_numbers
from doomgen.engine.source import without_comments

DATA_DIR = Path(__file__).resolve().parents[1] / "src" / "doomgen" / "engine" / "data"
ZDOOM_VERSION = "2.8.1"
ZDOOM_URL = f"https://github.com/rheit/zdoom/archive/refs/tags/{ZDOOM_VERSION}.zip"
GZDOOM_VERSION = "4.14.2"
GZDOOM_URL = f"https://raw.githubusercontent.com/ZDoom/gzdoom/g{GZDOOM_VERSION}/"
FREEDOOM_VERSION = "0.13.0"
FREEDOOM_URL = (
    "https://github.com/freedoom/freedoom/releases/download/"
    f"v{FREEDOOM_VERSION}/freedoom-{FREEDOOM_VERSION}.zip"
)
DOOM_COMMIT = "a77dfb96cb91780ca334d0d4cfd86957558007e0"
DOOM_URL = (
    f"https://raw.githubusercontent.com/id-Software/DOOM/{DOOM_COMMIT}/linuxdoom-1.10/"
)
PRBOOM_VERSION = "2.6.66"
BOOM_URL = (
    "https://raw.githubusercontent.com/coelckers/prboom-plus/"
    f"v{PRBOOM_VERSION}/prboom2/src/"
)
NO_LINE_TYPE = 0
# PrBoom takes these from MBF.
LINES_NOT_IN_BOOM = {271, 272}
THINGS_NOT_IN_BOOM = {888, 14164}
FLAGS_NOT_IN_BOOM = {"MTF_FRIEND", "MTF_RESERVED"}
CORRECTED_PARAMETERS = {  # Where the comments in GZDoom say nothing or are wrong
    "Floor_RaiseToLowest": "tag, unused, change",
    "Sector_SetHealth": "tag, part, health",
    "Sector_SetPortal": "tag, kind, plane, mark, alpha",
}
FLAT_SIZE = 64
LINE_FLAGS_SHIFT = 9  # P_TranslateLineDef in the engine's p_xlat.cpp

LINE_TYPE = re.compile(r"^\s*(\d+)\s*=\s*([\w|\s]+?),\s*(\w+)\s*\((.*?)\)", re.M)
SPECIAL = re.compile(r"DEFINE_SPECIAL\((\w+),\s*(\d+),\s*-?\d+,\s*-?\d+,\s*(\d+)\)")
PARAMETERS = re.compile(r"^FUNC\(LS_(\w+)\)\s*//\s*\w+\s*\((.*?)\)", re.M)
ENUM_ENTRY = re.compile(r"(\w+)\s*(?:=\s*(-?\w+))?\s*(?:,|$)")
SECTOR_TYPE = re.compile(r"^\s*sector\s+(\d+)\s*=\s*(\w+)\s*(nobitmask)?", re.M)
SECTOR_BITS = re.compile(r"^\s*sector bitmask (0x\w+) (?:clear|<<= (\d+));", re.M)
FLAG = re.compile(r"\b((?:ML|MTF|BTF)_\w+)\s*=\s*(0x\w+)")
ACTIVATION = re.compile(r"\bSPAC_(\w+)\s*=\s*1<<(\d+)")
TEXT_KEY = re.compile(
    r"case NAME_(\w+):\s*(?:CHECK_N\([^)]*\)\s*)?"
    r"Flag\([tl][hd]->(?:flags|activation), (\w+), key\)"
)
TEXT_BLOCK = re.compile(r"^\tvoid Parse(\w+)\(", re.M)
TEXT_FIELD = re.compile(
    r"case NAME_(\w+):|Check(\w+)\(key|\b(Flag)\(|\b(break|continue);"
)
GENERIC_BODY = re.compile(
    r"^FUNC\(LS_(Generic_(?:Door|Lift|Floor|Ceiling))\)\s*\{(.*?)^\}", re.S | re.M
)
GENERIC_KIND = re.compile(
    r"(?:case (\d+)|default):\s*type = D\w+::(door|plat|floor|ceil)(\w+);"
)
GROUPS = {"door": "Door", "plat": "Plat", "floor": "Floor", "ceil": "Ceiling"}
RAISES = 8  # The bit of the last argument of Generic_Floor and Generic_Ceiling
TEXT_BLOCKS = {"thing", "linedef", "sidedef", "sector"}
TEXT_KINDS = {
    "Int": "int",
    "Float": "float",
    "Fixed": "float",
    "Angle": "float",
    "Coordinate": "float",
    "Bool": "bool",
    "Flag": "bool",
    "String": "str",
}
GENERALIZED_TRIGGERS = re.compile(r"enum\s*\{([^{}]*)\} triggertype_e;")
TRIGGER_CASES = (
    re.compile(  # Those that repeat, those that do not, and what starts them
        r"((?:case \w+:\s*)+)flags \|= ML_REPEAT_SPECIAL;\s*"
        r"((?:case \w+:\s*)+)[^{}]*?ld->activation = SPAC_(\w+);\s*break;"
    )
)
TRIGGERS_BEHIND_LINE = re.compile(r"\(special & 7\) == (\w+)")
ARGUMENTS = {  # Numbers in the code of actions that the engine has no names for
    "DOOR_LIKE_BOOM": ("p_lnspec.cpp", r"if \(arg2 & (\d+)\) boomgen = true;"),
    "DOOR_BEHIND_LINE": ("p_lnspec.cpp", r"if \(arg2 & (\d+)\)\s*\{\s*tag = 0;"),
    "FLOOR_NOT_ADJUSTED": ("p_lnspec.cpp", r"floorLowerToHighest,.*\(arg2-(\d+)\)"),
    "CHANGE": ("p_floor.cpp", r"if \(change & (\d+)\)\s*\{\s*if \(change & \d+\)"),
    "CHANGE_LIKE_NEIGHBOR": (
        "p_floor.cpp",
        r"if \(change & \d+\)\s*\{\s*if \(change & (\d+)\)",
    ),
    "SCROLL_LIKE_LINE": (
        "p_spec.cpp",
        r"l->args\[1\] & (\d+)\)\s*\{\s*dx = l->dx >> SCROLL_SHIFT",
    ),
    "SCROLL_ONLY_THINGS": (
        "p_spec.cpp",
        r"case Scroll_Floor:\s*if \(l->args\[2\] != (\d+)\)",
    ),
}
FOLDER = re.compile(r'!strncmp\(iname, "(\w+)/", \d+\)\s*\? (ns_\w+)')
MARKERS = re.compile(r'SetNamespace\("(\w+)_START", "\w+", (ns_\w+)')
SECTOR_DAMAGE = re.compile(
    r"case (dDamage_\w+):\s*P_SetupSectorDamage\(sector, (\d+), (\d+), \d+, \w+, 0\)"
)
SECTOR_BITS_DAMAGE = re.compile(
    r"special & DAMAGE_MASK\) == (0x\w+)\)\s*\{\s*P_SetupSectorDamage\(sector, (\d+),"
)
LIMIT = re.compile(r"#define\s+(STEEPSLOPE|FRACBITS|TICRATE|SCROLL_SHIFT)\s+(\d+)")
SCRIPT_EVENT = re.compile(r"\bSCRIPT_(\w+)\s*=\s*(\d+)")
MAX_ACTIVATION = 7  # What fits in ML_SPAC_MASK
LOCK = re.compile(r"^Lock\s+(\d+)\s+Doom\s*\{(.*?)^\}", re.S | re.M)
LOCK_KEYS = re.compile(r"^\s*(?:Any\s*\{([\w ]+)\}|(\w+)\s*$)", re.M)
SKILL = re.compile(r"^skill\s+(\w+)\s*\{(.*?)^\}", re.S | re.M)
SETTING = re.compile(r"^\s*(\w+)(?:\s*=\s*(\S+))?", re.M)
CASE = re.compile(r"\bcase\s+(\d+)\s*:|\bspecial\s*==\s*(\d+)")
CASES = re.compile(r"\bspecial\s*>=\s*(\d+)\s*&&\s*special\s*<=\s*(\d+)")
DEFINITION = re.compile(r"^#define\s+(\w+)\s+(0x\w+|\d+)", re.M)
THING_OPTION = re.compile(r"\boptions\s*&\s*(\d+)")
GENERALIZED = re.compile(r"^\[(\w+)\]\s*\((\w+),\s*(\w+)\)\s*\{(.*?)^\}", re.S | re.M)
CHOICES = re.compile(r"(flags|arg\d)\s*\|?=\s*(\w+)\s*(?:\[(.*?)\])?", re.S)
ACTOR = re.compile(r"^ACTOR (\w+)(?: : (\w+))?[^{]*\{(.*?)^\}", re.S | re.M | re.I)
PROPERTY = re.compile(r'^\s*([\w.]+) +"?(\w+)"?(?:, *(\d+))?\s*$', re.M)
FIRE = re.compile(r"\bA_Fire\w+")
FUNCTION = re.compile(
    r"^(?:DEFINE_ACTION_FUNCTION\(\w+, |void )(\w+)[^{;]*\{(.*?)^\}", re.S | re.M
)
PELLETS = re.compile(r"for \(i=0 ; i<(\d+) ;")
DICE = re.compile(r"damage = (\d+)\*\(pr_\w+\(\)%(\d+)\+1\);")
MISSILE = re.compile(r'FindClass\("(\w+)"\)')
MISSILE_FACTOR = 4.5  # On average, by GetMissileDamage in the engine's p_mobj.cpp
THING_FILES = "mapinfo/common.txt", "mapinfo/doomitems.txt"
THING_NUMBER = re.compile(r"^\s*(\d+),\s*//\s*doomednum", re.M)
STARTS = (1, 2, 3, 4, 11)  # P_SpawnMapThing treats these on its own
SECTOR_MASKS = ("DAMAGE_MASK", "SECRET_MASK", "FRICTION_MASK", "PUSH_MASK")


class EngineFiles:
    """ZDoom's source code; `read` and `names` look in its game data."""

    DATA = f"zdoom-{ZDOOM_VERSION}/wadsrc/static/"
    CODE = f"zdoom-{ZDOOM_VERSION}/src/"

    def __init__(self, archive: ZipFile):
        self._archive = archive

    def read(self, name: str) -> str:
        return without_comments(self.read_raw(self.DATA + name))

    def read_code(self, name: str) -> str:
        return without_comments(self.read_raw(self.CODE + name))

    def names(self, folder: str) -> list[str]:
        """Files in a folder of the game data."""
        return [
            name.removeprefix(self.DATA)
            for name in self._archive.namelist()
            if name.startswith(self.DATA + folder) and not name.endswith("/")
        ]

    def read_raw(self, path: str) -> str:
        """A file with its comments."""
        return self._archive.read(path).decode("latin-1").replace("\r\n", "\n")


def read_actors(files: EngineFiles) -> Iterator[tuple]:
    """Name, parent, kind of item, sizes and flags of every actor class."""
    folders = "actors/shared/", "actors/doom/"
    names = [name for folder in folders for name in files.names(folder)]
    text = "\n".join(files.read(name) for name in ["actors/actor.txt", *names])
    actors = ActorReader(text).actors()
    for _, actor in sorted(actors.items()):
        yield (*astuple(actor)[:-1], " ".join(sorted(actor.flags)))


class ActorText(NamedTuple):
    """An actor of Doom as it is written, with its `properties` in lower case."""

    name: str
    parent: str
    body: str

    @property
    def properties(self) -> dict[str, str]:
        return {name.lower(): value for name, value, _ in PROPERTY.findall(self.body)}


def read_actor_texts(files: EngineFiles) -> dict[str, ActorText]:
    text = "\n".join(files.read(name) for name in files.names("actors/doom/"))
    return {found[0]: ActorText(*found) for found in ACTOR.findall(text)}


def read_weapons(files: EngineFiles) -> Iterator[tuple[str, str, int, int, float]]:
    """Name, ammo, how much of it is given and used, and the damage of a shot.

    The damage is the average if everything hits, without that of explosions.
    """
    actors = read_actor_texts(files)
    code = files.read_code("p_pspr.cpp") + files.read_code("g_doom/a_doomweaps.cpp")
    functions = dict(FUNCTION.findall(code))
    for name, actor in sorted(actors.items()):
        properties = actor.properties
        if "weapon.ammotype" not in properties:
            continue
        fire = functions[FIRE.search(actor.body)[0]]
        if missile := MISSILE.search(fire.replace('"BulletPuff"', "")):
            damage = MISSILE_FACTOR * int(actors[missile[1]].properties["damage"])
        else:
            pellets = PELLETS.search(fire)
            base, sides = DICE.search(fire + functions["P_GunShot"]).groups()
            damage = int(base) * (int(sides) + 1) / 2
            damage *= int(pellets[1]) if pellets else 1
        yield (
            name,
            properties["weapon.ammotype"],
            int(properties["weapon.ammogive"]),
            int(properties["weapon.ammouse"]),
            damage,
        )


def read_supplies(files: EngineFiles) -> Iterator[tuple[str, str, int]]:
    """Name, kind and amount of everything that gives ammo or health."""
    kinds = {"Health": "Health"}
    for name, actor in read_actor_texts(files).items():
        kind = name if actor.parent == "Ammo" else kinds.get(actor.parent)
        if kind:
            kinds[name] = kind
            yield name, kind, int(actor.properties["inventory.amount"])


def read_start_items(files: EngineFiles) -> Iterator[tuple[str, int]]:
    """What players have at the start, and how much of it."""
    player = read_actor_texts(files)["DoomPlayer"]
    for setting, name, amount in PROPERTY.findall(player.body):
        if setting == "Player.StartItem":
            yield name, int(amount or 1)


def read_line_types(files: EngineFiles) -> Iterator[tuple[int, str, int, str]]:
    """Number, action, flags and arguments."""
    constants = read_constants(files)
    text = files.read("xlat/base.txt") + files.read("xlat/doom.txt")
    lines = {int(number): rest for number, *rest in LINE_TYPE.findall(text)}
    for number, (flags, action, arguments) in sorted(lines.items()):
        known = {**constants, "lineid": number}
        values = [
            "tag" if argument.strip() == "tag" else str(evaluate(argument, known))
            for argument in arguments.split(",")
            if argument.strip()
        ]
        bits = evaluate(flags, known) << LINE_FLAGS_SHIFT
        yield number, action, bits, " ".join(values)


def read_sector_types(files: EngineFiles) -> Iterator[tuple]:
    """Number, name, the special in Hexen format, damage with its interval, and bits.

    The last is whether the type can be combined with bits that add to it.
    """
    constants = read_constants(files)
    damage = {
        name: (amount, interval)
        for name, amount, interval in SECTOR_DAMAGE.findall(
            files.read_code("p_spec.cpp")
        )
    }
    for number, name, no_bits in SECTOR_TYPE.findall(files.read("xlat/doom.txt")):
        harm = damage.get(name, (0, 0))
        yield int(number), name, constants[name], *harm, not no_bits


def read_sector_bits(files: EngineFiles) -> Iterator[tuple[int, int]]:
    """Bits of a sector type, and the factor that gives those in Hexen format."""
    for mask, shift in SECTOR_BITS.findall(files.read("xlat/doom.txt")):
        yield int(mask, 0), 1 << int(shift) if shift else 0


def read_sector_damage(files: EngineFiles) -> Iterator[tuple[int, int]]:
    """Bits that a sector type can have in Doom format, and their damage."""
    [factor] = (factor for _, factor in read_sector_bits(files) if factor)
    for bits, damage in SECTOR_BITS_DAMAGE.findall(files.read_code("p_spec.cpp")):
        yield int(bits, 0) // factor, int(damage)


def read_generalized_types(files: EngineFiles) -> Iterator[tuple]:
    """How the bits of Boom's generalized line types choose an action.

    Every row has an action, its first and last number, what the bits set, their
    mask, and the resulting values as `bits:value`.
    """
    constants = read_constants(files)
    for action, first, last, rules in GENERALIZED.findall(files.read("xlat/base.txt")):
        for target, mask, choices in CHOICES.findall(rules):
            pairs = [choice.split(":") for choice in choices.split(",") if choice]
            shift = LINE_FLAGS_SHIFT if target == "flags" else 0
            values = {
                int(bits, 0): evaluate(value, constants) << shift
                for bits, value in pairs
            } or {0: evaluate(mask, constants)}
            yield (
                action,
                int(first, 0),
                int(last, 0),
                target,
                int(mask, 0) if pairs else 0,
                " ".join(f"{bits}:{value}" for bits, value in values.items()),
            )


def read_generalized_triggers(files: EngineFiles) -> Iterator[tuple]:
    """What the lowest bits of these line types stand for, by number.

    Every row has what starts the action, whether it repeats, and whether it is for
    the area behind the line instead of those with the tag.
    """
    code = files.read_code("p_xlat.cpp")
    starts = {
        name: (activation, is_repeated)
        for repeated, single, activation in TRIGGER_CASES.findall(code)
        for names, is_repeated in ((repeated, True), (single, False))
        for name in re.findall(r"case (\w+):", names)
    }
    behind = TRIGGERS_BEHIND_LINE.findall(code)
    [names] = GENERALIZED_TRIGGERS.findall(code)
    for number, name in enumerate(re.findall(r"\w+", names)):
        yield number, *starts[name], name in behind


def read_generic_actions(files: EngineFiles) -> Iterator[tuple[str, str, int, int]]:
    """Action, its generic form, and the kind and direction that it has there."""
    code = files.read_code("p_lnspec.cpp")
    for generic, body in GENERIC_BODY.findall(code):
        for kind, group, name in GENERIC_KIND.findall(body):
            is_directed = generic in ("Generic_Floor", "Generic_Ceiling")
            direction = RAISES if is_directed and name.startswith("Raise") else 0
            yield f"{GROUPS[group]}_{name}", generic, int(kind or 0), direction


def read_all_actions(files: EngineFiles) -> Iterator[tuple[str, str, int, str]]:
    """Engine, name, number and parameters; for GZDoom only what it adds."""
    tags = {
        action: arguments.split().index("tag")
        for _, action, _, arguments in read_line_types(files)
        if "tag" in arguments.split()
    }
    known = {}
    for action in read_actions(
        files.read_raw(files.CODE + "p_lnspec.cpp"),
        files.read_code("actionspecials.h"),
        tags,
    ):
        known[action[0]] = action
        yield "zdoom", *action
    for name, number, names in read_actions(
        read_gzdoom("src/playsim/p_lnspec.cpp"),
        without_comments(read_gzdoom("src/playsim/actionspecials.h")),
        tags,
    ):
        _, _, old = known.get(name, (name, number, ""))
        # Scripts and maps already use ZDoom's names.
        parameters = old.split() + names.split()[len(old.split()) :]
        if name not in known or len(parameters) > len(old.split()):
            yield "gzdoom", name, number, " ".join(parameters)


def read_actions(
    code: str, specials: str, tags: Mapping[str, int]
) -> Iterator[tuple[str, int, str]]:
    """Name, number and parameters, which engines only name in comments."""
    comments = dict(PARAMETERS.findall(code)) | CORRECTED_PARAMETERS
    for name, number, count in SPECIAL.findall(specials):
        described = comments.get(name, "").split(",")
        parameters = [
            re.sub(r"\W+", "_", parameter).strip("_").lower()
            for parameter in described + [""] * (int(count) - len(described))
        ]
        yield (
            name,
            int(number),
            " ".join(
                parameter
                if parameter.isidentifier()
                else "tag"
                if index == tags.get(name)
                else f"arg{index}"
                for index, parameter in enumerate(parameters[: int(count)])
            ),
        )


def read_all_names(files: EngineFiles) -> Iterator[tuple[str, str, str, int]]:
    """Engine, kind, name and number; for GZDoom only the things that it adds."""
    for name in chain(read_names(files), read_arguments(files)):
        yield "zdoom", *name
    known = read_things(files)
    text = "".join(read_gzdoom(f"wadsrc/static/{name}") for name in THING_FILES)
    for number, name in read_numbers(without_comments(text)):
        if number not in known:
            yield "gzdoom", "thing", name, number


def read_things(files: EngineFiles) -> dict[int, str]:
    return dict(read_numbers("".join(map(files.read, THING_FILES))))


def read_names(files: EngineFiles) -> Iterator[tuple[str, str, int]]:
    """Kind, name and number of flags, activations, limits, script events and things."""
    # Bits that the engine reads together only have names in comments.
    for name, value in FLAG.findall(files.read_raw(files.CODE + "doomdata.h")):
        yield "flag", name, int(value, 0)
    for name, number in ACTIVATION.findall(files.read_code("doomdata.h")):
        if int(number) <= MAX_ACTIVATION:
            yield "activation", name, int(number)
    for file in "p_local.h", "basictypes.h", "doomdef.h", "p_spec.cpp":
        for name, number in LIMIT.findall(files.read_code(file)):
            yield "limit", name, int(number)
    for name, number in SCRIPT_EVENT.findall(files.read_code("p_acs.h")):
        yield "script event", name, int(number)
    for number, name in sorted(read_things(files).items()):
        yield "thing", name, number


def read_arguments(files: EngineFiles) -> Iterator[tuple[str, str, int]]:
    for name, (file, pattern) in ARGUMENTS.items():
        [number] = re.findall(pattern, files.read_code(file))
        yield "argument", name, int(number)


def read_text_keys(files: EngineFiles) -> Iterator[tuple[str, str]]:
    """Flag and key in text maps; the first key if there are several."""
    keys: dict[str, str] = {}
    for key, flag in TEXT_KEY.findall(files.read_code("p_udmf.cpp")):
        keys.setdefault(flag, key.lower())
    yield from keys.items()


def read_all_text_fields(files: EngineFiles) -> Iterator[tuple[str, str, str, str]]:
    """Engine, block, name and type; for GZDoom only the fields that it adds."""
    known = {
        (block, name): kind
        for block, name, kind in read_text_fields(files.read_code("p_udmf.cpp"))
    }
    for (block, name), kind in known.items():
        yield "zdoom", block, name, kind
    code = without_comments(read_gzdoom("src/maploader/udmf.cpp"))
    for block, name, kind in read_text_fields(code):
        if (block, name) not in known:
            yield "gzdoom", block, name, kind


def read_text_fields(code: str) -> Iterator[tuple[str, str, str]]:
    """Block, name and type of the fields in text maps."""
    starts = [*TEXT_BLOCK.finditer(code)]
    ends = [start.start() for start in starts[1:]] + [len(code)]
    for start, end in zip(starts, ends, strict=True):
        block = start[1].lower()
        if block not in TEXT_BLOCKS:
            continue
        names: list[str] = []
        for name, *kinds, stop in TEXT_FIELD.findall(code[start.start() : end]):
            if name:
                names.append(name.lower())
            elif kind := TEXT_KINDS.get("".join(kinds)):
                yield from ((block, field, kind) for field in names)
                names = []
            elif stop:
                names = []


def read_constants(files: EngineFiles) -> dict[str, int]:
    text = files.read("xlat/defines.i")
    constants = {
        name: int(value, 0)
        for name, value in re.findall(r"define\s+(\w+)\s*\((\w+)\)", text)
    }
    for body in re.findall(r"enum\s*\{(.*?)\}", text, re.S):
        value = -1
        for name, given in ENUM_ENTRY.findall(body):
            value = int(given, 0) if given else value + 1
            constants[name] = value
    return constants


def evaluate(expression: str, constants: dict[str, int]) -> int:
    """Value of numbers and constants, which may be joined by `|`, `/` or `*`."""
    for sign, join in ("|", or_), ("/", floordiv), ("*", mul):
        first, found, last = expression.rpartition(sign)
        if found:
            return int(join(evaluate(first, constants), evaluate(last, constants)))
    term = expression.strip()
    return constants[term] if term in constants else int(term, 0)


def read_folders(files: EngineFiles) -> Iterator[tuple[str, str]]:
    """Folder in an archive, and the start of the markers for the same in a WAD."""
    markers = MARKERS.findall(files.read_code("resourcefiles/file_wad.cpp"))
    prefixes = {space: prefix for prefix, space in markers}
    code = files.read_code("resourcefiles/resourcefile.cpp")
    for folder, space in FOLDER.findall(code):
        if space in prefixes:
            yield folder, prefixes[space]


def read_locks(files: EngineFiles) -> Iterator[tuple[int, str]]:
    """Number and keys; a lock needs one key of each group."""
    known = {*read_things(files).values()}
    for number, body in LOCK.findall(files.read("lockdefs.txt")):
        groups = [(some or one).split() for some, one in LOCK_KEYS.findall(body)]
        yield (
            int(number),
            " ".join("|".join(key for key in keys if key in known) for keys in groups),
        )


def read_skills(files: EngineFiles) -> Iterator[tuple[int, str, str, str, bool, bool]]:
    """Number, name, factors for damage and ammo, and what monsters do."""
    skills = SKILL.findall(files.read("mapinfo/doomcommon.txt"))
    for number, (name, body) in enumerate(skills, start=1):
        settings = dict(SETTING.findall(body))
        yield (
            number,
            name,
            settings.get("DamageFactor", "1"),
            settings.get("AmmoFactor", "1"),
            "FastMonsters" in settings,
            "RespawnTime" in settings,
        )


def read_textures(wad: WAD) -> Iterator[tuple[str, int, int, bool]]:
    """Name, width and height of all wall textures and flats."""
    for name, texture in Textures(wad.txdefs).items():
        yield name, texture.width, texture.height, False
    for name in wad.flats:
        yield name, FLAT_SIZE, FLAT_SIZE, True


def read_engines() -> Iterator[tuple[str, str, str, str, int]]:
    """What the engines know that have less than ZDoom.

    Every row has a name, line types, things, sector types and the flags of things.
    """
    for engine, url in (("vanilla", DOOM_URL), ("boom", BOOM_URL)):
        files = {
            name: download(url + name).decode("latin-1").replace("\r\n", "\n")
            for name in (
                "p_spec.c",
                "p_switch.c",
                "p_setup.c",
                "p_mobj.c",
                "p_spec.h",
                "doomdef.h",
                "info.c",
            )
        }
        rules = files["p_spec.c"] + files["p_switch.c"] + files["p_setup.c"]
        lines = {int(first or second) for first, second in CASE.findall(rules)}
        for first, last in CASES.findall(rules):
            lines.update(range(int(first), int(last) + 1))
        masks = dict(DEFINITION.findall(files["p_spec.h"]))
        if "GenEnd" in masks:
            lines.update(
                range(int(masks["GenCrusherBase"], 0), int(masks["GenEnd"], 0))
            )
        things = {*STARTS, *map(int, THING_NUMBER.findall(files["info.c"]))}
        yield (
            engine,
            to_ranges(lines - LINES_NOT_IN_BOOM - {NO_LINE_TYPE}),
            to_ranges(things - THINGS_NOT_IN_BOOM),
            to_ranges(read_sector_numbers(files["p_spec.c"], masks)),
            sum(read_thing_flags(files["doomdef.h"], files["p_mobj.c"])),
        )


def read_sector_numbers(code: str, masks: Mapping[str, str]) -> set[int]:
    """Sector types that the engine knows, with every combination of Boom's bits."""
    numbers = {0}
    for part in code.split("switch")[1:]:
        header, _, body = part.partition("{")
        if "sector->special" in header:
            numbers.update(int(number) for number, _ in CASE.findall(body) if number)
    bits = [int(masks[name], 0) for name in SECTOR_MASKS if name in masks]
    if not bits:
        return numbers
    lowest = min(mask & -mask for mask in bits)
    return {
        number | high for number in numbers for high in range(0, sum(bits) + 1, lowest)
    }


def read_thing_flags(definitions: str, code: str) -> set[int]:
    named = {
        int(value, 0)
        for name, value in DEFINITION.findall(definitions)
        if name.startswith("MTF_") and name not in FLAGS_NOT_IN_BOOM
    }
    return named | {int(value) for value in THING_OPTION.findall(code)}


def to_ranges(numbers: Iterable[int]) -> str:
    """Sorted numbers in which `3-5` stands for 3, 4 and 5."""
    ranges: list[list[int]] = []
    for number in sorted(numbers):
        if ranges and ranges[-1][-1] == number - 1:
            ranges[-1][1:] = [number]
        else:
            ranges.append([number])
    return " ".join("-".join(map(str, ends)) for ends in ranges)


def read_gzdoom(name: str) -> str:
    return download(GZDOOM_URL + name).decode("latin-1").replace("\r\n", "\n")


def download(url: str) -> bytes:
    with urlopen(url, timeout=60) as response:
        return response.read()


def open_archive(url: str) -> ZipFile:
    return ZipFile(io.BytesIO(download(url)))


def open_wad(archive: ZipFile, name: str) -> WAD:
    with TemporaryDirectory() as folder:
        file = WadIO(archive.extract(name, folder))
        wad = WAD(file)
        file.close()
    return wad


def to_csv(header: str, rows: Iterable[tuple]) -> str:
    text = io.StringIO()
    writer = csv.writer(text, lineterminator="\n")
    writer.writerow(header.split())
    writer.writerows(
        [int(v) if isinstance(v, bool) else v for v in row] for row in rows
    )
    return text.getvalue()


def create_tables() -> dict[str, str]:
    """Contents of every data file, by file name."""
    files = EngineFiles(open_archive(ZDOOM_URL))
    freedoom = open_wad(
        open_archive(FREEDOOM_URL), f"freedoom-{FREEDOOM_VERSION}/freedoom2.wad"
    )
    return {
        "version.txt": (
            f"ZDoom {ZDOOM_VERSION}\nGZDoom {GZDOOM_VERSION}\n"
            f"Freedoom {FREEDOOM_VERSION}\nPrBoom+ {PRBOOM_VERSION}\n"
            f"Doom {DOOM_COMMIT}\n"
        ),
        "actors.csv": to_csv(
            "name parent item radius height step_height health speed flags",
            read_actors(files),
        ),
        "weapons.csv": to_csv("name ammo given used damage", read_weapons(files)),
        "supplies.csv": to_csv("name kind amount", sorted(read_supplies(files))),
        "start_items.csv": to_csv("name amount", read_start_items(files)),
        "line_types.csv": to_csv(
            "number action flags arguments", read_line_types(files)
        ),
        "generalized_types.csv": to_csv(
            "action first last target mask values", read_generalized_types(files)
        ),
        "generalized_triggers.csv": to_csv(
            "number activation repeats is_behind_line",
            read_generalized_triggers(files),
        ),
        "generic_actions.csv": to_csv(
            "name generic kind direction", read_generic_actions(files)
        ),
        "actions.csv": to_csv("engine name number parameters", read_all_actions(files)),
        "sector_types.csv": to_csv(
            "number name special damage interval allows_bits",
            read_sector_types(files),
        ),
        "sector_bits.csv": to_csv("mask factor", read_sector_bits(files)),
        "sector_damage.csv": to_csv("bits damage", read_sector_damage(files)),
        "names.csv": to_csv("engine kind name number", read_all_names(files)),
        "text_keys.csv": to_csv("flag key", read_text_keys(files)),
        "text_fields.csv": to_csv(
            "engine block name kind", read_all_text_fields(files)
        ),
        "folders.csv": to_csv("folder markers", read_folders(files)),
        "locks.csv": to_csv("number keys", read_locks(files)),
        "skills.csv": to_csv(
            "number name damage ammo is_fast is_respawning", read_skills(files)
        ),
        "engines.csv": to_csv(
            "name line_types things sector_types thing_flags", read_engines()
        ),
        "textures.csv": to_csv(
            "name width height is_flat", sorted(read_textures(freedoom))
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="only compare")
    check = parser.parse_args().check

    tables = create_tables()
    if check:
        outdated = [
            name
            for name, content in tables.items()
            if not (DATA_DIR / name).is_file()
            or (DATA_DIR / name).read_text("utf-8") != content
        ]
        if outdated:
            raise SystemExit(f"Outdated engine data: {', '.join(outdated)}")
        return
    for name, content in tables.items():
        (DATA_DIR / name).write_text(content, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
