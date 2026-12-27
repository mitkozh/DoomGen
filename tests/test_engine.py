"""Maps behave in ViZDoom the way DoomGen says they do."""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import pytest
from numpy.typing import NDArray
from shapely.affinity import translate
from shapely.geometry import box

from doomgen import (
    BOOM,
    DOOM,
    HEXEN,
    UDMF,
    Action,
    Activation,
    Area,
    Balcony,
    Bridge,
    BuiltMap,
    CellularAutomaton,
    Conveyor,
    Corridor,
    Crusher,
    Damage,
    DiffusionLimitedAggregation,
    Door,
    DrunkardsWalk,
    Exit,
    Grate,
    Key,
    Lift,
    LSystem,
    Map,
    MidpointDisplacement,
    MovingWall,
    NoiseThreshold,
    Opening,
    Openings,
    Part,
    Patrol,
    Prim,
    Ramp,
    Resources,
    RoomGrid,
    Rooms,
    ScatteredThings,
    Script,
    ScriptCode,
    ScriptType,
    ScriptVariable,
    Style,
    SwingingDoor,
    Switch,
    Teleporter,
    Terrain,
    Thing,
    ThingType,
    Tile,
    Trigger,
    Tripwire,
    VariableScope,
    Voronoi,
    Water,
    WaveFunctionCollapse,
    Window,
    Zone,
    circle,
    rect,
)
from doomgen.construction.assembler import MapAssembler
from doomgen.construction.borders import Border
from doomgen.construction.motions import Heights, Level, Motion, MovesAnywhere
from doomgen.construction.movers import find_motion
from doomgen.construction.site import Site
from doomgen.engine import ACTIONS
from doomgen.engine.limits import MAX_STEP_HEIGHT, PLAYER_HEIGHT, PLAYER_RADIUS
from doomgen.engine.specials import LinedefFlags, SectorSpecial
from doomgen.engine.tables import GENERIC_ACTIONS, WEAPONS
from doomgen.engine.things import ENGINE_THINGS, PLAYER_STARTS
from examples.dandelion import make_dandelion
from examples.endless_maps import make_batch, play
from examples.geometry_styles import with_style

pytest.importorskip("vizdoom")

import vizdoom  # noqa: E402

from tests.engine import FREEDOOM, Game  # noqa: E402
from tests.helpers import acc_runs  # noqa: E402

LEAVE = Action("Exit_Normal")

STYLES = ["exact", "voronoi", "mixed"]
FORMATS = [DOOM, HEXEN, UDMF]
each_format = pytest.mark.parametrize("format", FORMATS, ids=["doom", "hexen", "udmf"])


@each_format
@pytest.mark.parametrize(
    "example", [*map(with_style, STYLES), make_dandelion(7)], ids=[*STYLES, "dandelion"]
)
def test_the_engine_loads_what_was_built(example, format, tmp_path):
    built = replace(example, format=format).build()

    with Game(built, tmp_path, inspect=True) as game:
        sectors, things = game.state.sectors, game.state.objects

    assert Counter((s.floor_height, s.ceiling_height) for s in sectors) == Counter(
        (s.floor_height, s.ceiling_height) for s in built.data.sectors
    )
    assert {
        (frozenset({(line.x1, line.y1), (line.x2, line.y2)}), line.is_blocking)
        for sector in sectors
        for line in sector.lines
    } == find_walls(built)
    assert Counter(thing.name.lower() for thing in things) == Counter(
        ENGINE_THINGS.actor(thing.type).name.lower()
        for thing in built.data.things
        if thing.type != ThingType.PLAYER2_START
    )


def find_walls(built: BuiltMap) -> set[tuple[frozenset[tuple[int, int]], bool]]:
    """Both ends of every line, and whether it stops players."""
    corners = [(vertex.x, vertex.y) for vertex in built.data.vertices]
    return {
        (
            frozenset({corners[line.start_vertex], corners[line.end_vertex]}),
            bool(line.flags & LinedefFlags.BLOCKING),
        )
        for line in built.data.linedefs
    }


def test_engine_and_tables_agree_on_things(tmp_path):
    invisible = {
        ThingType.DEATHMATCH_START,
        ThingType.MONSTER_SPAWNER,
        ThingType.TELEPORT_LANDING,
        ThingType.MAP_SPOT,
        ThingType.PATROL_POINT,
    }
    kinds = [kind for kind in ThingType if kind not in {*PLAYER_STARTS, *invisible}]
    things = [
        Thing(kind, 300 * (index % 9), 300 * (index // 9))
        for index, kind in enumerate(kinds, start=1)
    ]
    hall = Area("hall", box(-200, -200, 2600, 2900))
    start = Thing(ThingType.PLAYER1_START, 0, 0)
    built = Map((hall, start, *things), bounds=(-300, -300, 3000, 3000)).build()

    with Game(built, tmp_path, inspect=True) as game:
        names = Counter(thing.name.lower() for thing in game.state.objects)
    assert names == Counter(
        ["doomplayer", *(ENGINE_THINGS.actor(kind).name.lower() for kind in kinds)]
    )


@pytest.mark.filterwarnings("ignore:.*cannot be reached")
def test_any_walk_needs_a_text_map(tmp_path):
    lower = Action("Floor_LowerToLowest", tag=5)
    parts = (
        Area("start", box(0, -128, 200, 128)),
        Area("hall", box(200, -128, 400, 128)),
        Area("barrier", box(400, -128, 500, 128), floor=64, tag=5, must_reach=False),
        ActionLine("start", "hall", lower, Trigger(Activation.ANY_WALK)),
        Opening("hall", "barrier"),
        Thing("PLAYER1_START", 64, 0),
    )
    built = Map(parts).build()

    assert built.data.format is UDMF
    with Game(built, tmp_path) as game:
        assert game.walk([(450, 0)], tics=200)


def test_split_walls_look_like_whole_ones(tmp_path):
    hall = Area("hall", box(-256, -256, 256, 256), style=Style(wall_texture="BRICK7"))
    closets = [Area(f"closet {x}", box(x, 256, x + 50, 300)) for x in (-90, 0, 75)]
    start = Thing(ThingType.PLAYER1_START, 0, 0, angle=90)

    def look(*parts: Part) -> NDArray[Any]:
        built = Map(parts, bounds=(-512, -512, 512, 512)).build()
        with Game(built, tmp_path) as game:
            return game.picture

    differences = look(hall, start) != look(hall, *closets, start)
    assert differences.mean() < 0.01


@pytest.mark.parametrize("style", STYLES)
def test_players_can_walk_along_every_path(style, tmp_path):
    example = with_style(style)
    parts = tuple(
        part
        for part in example.parts
        if not isinstance(part, Thing) or part.kind == "PLAYER1_START"
    )
    built = replace(example, parts=parts).build()
    areas = [part.name for part in parts if isinstance(part, Area)]

    with Game(built, tmp_path) as game:
        reached = [
            area for area in areas if game.walk(built.plan.path(game.position, area))
        ]

    assert reached == areas


WAYS = "way", "way", "way", "way"
GENERATED: dict[str, tuple[Part, ...]] = {
    **{
        type(style).__name__: (
            Area("start", box(-400, 400, 0, 800)),
            Area("cave", box(0, 0, 1400, 1400), geometry=style),
            Area("goal", box(1600, 400, 2000, 800)),
            Opening("start", "cave"),
            Corridor("cave", "goal"),
        )
        for style in (
            CellularAutomaton(),
            DrunkardsWalk(),
            DiffusionLimitedAggregation(),
            NoiseThreshold(),
            MidpointDisplacement(),
            LSystem(),
        )
    },
    "Terrain": (
        Area("start", box(0, 0, 1400, 1400), 0, 256),
        Terrain("start", levels=5, rise=20),
    ),
    "Rooms": (Rooms(box(0, 0, 1600, 1600), Voronoi(7), links=Prim(), name="start"),),
    "WaveFunctionCollapse": (
        WaveFunctionCollapse(
            (
                Tile((Area("hall", rect(0, 0, 512, 512)),), WAYS),
                Tile((Area("way", rect(0, 0, 512, 96)),), ("way", "", "way", "")),
                Tile((Area("end", rect(64, 0, 384, 256)),), ("way", "", "", "")),
                Tile(),
            ),
            3,
            3,
        ),
    ),
}


@pytest.mark.parametrize("name", GENERATED)
def test_players_can_walk_through_generated_maps(name, tmp_path):
    first = next(
        part for part in Map(GENERATED[name]).expanded().parts if isinstance(part, Area)
    )
    start = ScatteredThings("PLAYER1_START", first.name)
    built = Map((*GENERATED[name], start), seed=5).build()
    spots = [
        spot
        for area in built.plan.areas
        for spot in built.plan.spots(area, 3, spacing=256)
    ]

    with Game(built, tmp_path) as game:
        reached = [
            spot for spot in spots if game.walk(built.plan.path(game.position, spot))
        ]

    assert len(spots) > 3
    assert reached == spots


@each_format
@pytest.mark.parametrize(
    "special, is_harmful, is_secret",
    [
        (SectorSpecial.NORMAL, False, False),
        (SectorSpecial.DAMAGE_5, True, False),
        (SectorSpecial.DAMAGE_20, True, False),
        (SectorSpecial.SECRET, False, True),
    ],
)
def test_special_floors_work_in_every_format(
    special, is_harmful, is_secret, format, tmp_path
):
    built = Map(
        (
            Area("hall", box(0, -128, 512, 128), special=special),
            Thing("PLAYER1_START", 64, 0),
        ),
        format=format,
    ).build()

    with Game(built, tmp_path) as game:
        game.wait(70)

        assert (game.health < 100) == is_harmful
        assert game.secrets_found == is_secret


@each_format
def test_secrets_can_take_health(format, tmp_path):
    hall = Area("hall", box(0, -128, 512, 128), damage=Damage(10), is_secret=True)
    built = Map((hall, Thing("PLAYER1_START", 64, 0)), format=format).build()

    with Game(built, tmp_path) as game:
        game.wait(66)

        assert game.health == pytest.approx(80, abs=10)
        assert game.secrets_found


@each_format
@pytest.mark.parametrize("special, damage", [(0x20, 5), (0x40, 10), (0xE0, 20)])
def test_boom_bits_work_in_every_format(special, damage, format, tmp_path):
    hall = Area("hall", box(0, -128, 512, 128), special=special)
    built = Map((hall, Thing("PLAYER1_START", 64, 0)), format=format).build()

    with Game(built, tmp_path) as game:
        game.wait(66)

        assert game.health == pytest.approx(100 - 2 * damage, abs=damage)
        assert game.secrets_found == bool(special & 0x80)


@pytest.mark.parametrize(
    "damage, health", [(Damage(10), 80), (Damage(3, 10), 82), (Damage(-5), 100)]
)
def test_floors_take_health(damage, health, tmp_path):
    hall = Area("hall", box(0, -128, 512, 128), damage=damage)
    built = Map((hall, Thing("PLAYER1_START", 64, 0))).build()

    with Game(built, tmp_path) as game:
        game.wait(66)

        assert game.health == pytest.approx(health, abs=damage.amount)


def test_light_can_have_a_color(tmp_path):
    style = Style("FLAT19", "FLAT19", light_color="#ff0000")
    hall = Area("hall", box(0, -128, 512, 128), style=style)
    built = Map((hall, Thing("PLAYER1_START", 64, 0))).build()

    with Game(built, tmp_path) as game:
        red, _, blue = game.picture[:, :60].reshape(3, -1).mean(axis=1)

    assert red > 3 * blue


@each_format
@pytest.mark.parametrize("ends", [("low", "high"), ("high", "low")])
@pytest.mark.parametrize("y, top", [(0, 160), (400, 96)], ids=["steep", "diagonal"])
def test_slopes_are_walked_both_ways(y, top, ends, format, tmp_path):
    low = Area("low", circle(0, 0, 200))
    high = Area("high", circle(600, y, 200), top, top + 128)
    start = Thing("PLAYER1_START", 0, 0)
    built = Map((low, high, start, Ramp(*ends, name="ramp")), format=format).build()

    with Game(built, tmp_path) as game:
        assert game.walk(built.plan.path("low", "ramp"))
        game.wait(70)
        height = game.height
        game.wait(35)
        assert 0 < game.height < top
        assert game.height == pytest.approx(height, abs=0.1)
        assert game.walk(built.plan.path("ramp", "high")) and game.height == top
        assert game.walk(built.plan.path("high", "low")) and game.height == 0


@each_format
def test_players_walk_on_a_bridge_and_below(format, tmp_path):
    parts = (
        Area("west", box(-400, -128, -128, 128)),
        Area("pit", box(-128, -128, 128, 128), floor=-128),
        Area("east", box(128, -128, 400, 128)),
        Bridge("pit", box(-128, -32, 128, 32), floor=0),
        Openings(),
        Thing("PLAYER1_START", -300, 0),
    )
    built = Map(parts, format=format).build()

    with Game(built, tmp_path) as game:
        assert game.walk([(0, 0)]) and game.height == 0
        assert game.walk([(300, 0), (0, 0), (0, 90)]) and game.height == -128
        assert game.walk([(0, -90)]) and game.height == -128


class TestPieces:
    """Every piece is on the way from the start to the east."""

    HALL = Area("hall", box(0, -128, 1024, 128))
    START = Thing("PLAYER1_START", 64, 0)
    PIECE = box(256, -128, 512, 128)

    def play(self, *parts: Part, folder: Path, **settings: Any) -> Game:
        built = Map((self.HALL, *parts, self.START), **settings).build()
        return Game(built, folder)

    def test_conveyors_carry_players(self, tmp_path):
        conveyor = Conveyor("hall", 0, 2, self.PIECE)
        with self.play(conveyor, folder=tmp_path) as game:
            game.move_to((280, 0))
            game.wait(40)
            x, _ = game.position
            game.wait(35)

            assert game.position[0] - x == pytest.approx(70, abs=2)

    def test_crushers_hurt_who_stays(self, tmp_path):
        with self.play(Crusher("hall", self.PIECE), folder=tmp_path) as game:
            game.wait(400)
            assert game.health == 100
            game.walk([(384, 0)])
            game.wait(400)
            assert game.health < 100

    def test_players_swim(self, tmp_path):
        pool = Area("pool", self.PIECE, floor=-96)
        parts = pool, Openings(), Water("pool", surface=0)
        with self.play(*parts, folder=tmp_path) as game:
            game.walk([(384, 0)])
            game.wait(10)
            assert -96 < game.height < 0

    @pytest.mark.parametrize("is_blocking", [True, False])
    def test_grates_can_be_walked_through(self, is_blocking, tmp_path):
        room = Area("room", box(1024, -128, 1280, 128), must_reach=False)
        grate = Grate("hall", "room", "STARTAN3", is_blocking=is_blocking)
        with self.play(room, grate, folder=tmp_path) as game:
            assert game.walk([(1200, 0)], tics=300) != is_blocking

    def test_switches_on_walls_are_in_reach(self, tmp_path):
        switch = Switch("hall", (500, 128), action=LEAVE, on_wall=True)
        with self.play(switch, folder=tmp_path) as game:
            assert not game.walk([(500, 64), (500, 120)], tics=300)
            assert game.reward == 1

    @pytest.mark.skipif(not acc_runs(), reason="acc does not run here")
    def test_patrols_walk_around(self, tmp_path):
        corners = ((400, 90), (900, 90), (900, -90), (400, -90))
        patrol = Patrol("Demon", corners, name="guard")
        hall = replace(self.HALL, must_reach=False)
        cell = Area("cell", box(0, 200, 128, 328))
        built = Map((hall, cell, patrol, Thing("PLAYER1_START", 64, 264))).build()
        with Game(built, tmp_path, inspect=True) as game:
            visited = set()
            for _ in range(60):
                game.wait(10)
                [demon] = game.positions("Demon")
                visited |= {at for at in corners if math.dist(at, demon) < 64}

        assert visited == {*corners}


@each_format
def test_doors_start_closed_and_open(format, tmp_path):
    built = Map(
        (
            Area("hall", box(0, -128, 256, 128)),
            Area("vault", box(256, -128, 512, 128)),
            Door("hall", "vault", name="door"),
            Thing("PLAYER1_START", 64, 0),
        ),
        format=format,
    ).build()

    assert built.sector("door").is_closed
    with Game(built, tmp_path) as game:
        assert game.walk([(400, 0)], tics=300)


@pytest.mark.skipif(not acc_runs(), reason="acc does not run here")
@pytest.mark.parametrize("format", [None, UDMF], ids=["hexen", "udmf"])
def test_scripts_run(format, tmp_path):
    hall = Area("hall", box(-128, -128, 128, 128))
    start = Thing("PLAYER1_START", 0, 0)
    scripts = (
        ScriptVariable("reward", scope=VariableScope.GLOBAL, index=0),
        Script(ScriptType.ENTER, "while (TRUE) { Delay(35); reward += 1.0; }"),
        Script(ScriptType.ENTER, "SetActorProperty(0, APROP_Health, 42);"),
    )
    built = Map((hall, start, *scripts), format=format).build()

    with Game(built, tmp_path) as game:
        game.wait(80)

        assert (game.health, game.reward) == (42, 2)


@dataclass(frozen=True)
class ActionLine(Part):
    """An opening that starts an action."""

    start: str
    end: str
    action: Action
    trigger: Trigger

    def connect(self, site: Site) -> None:
        site.connect(self, self.start, self.end, Border(self.action, self.trigger))


@pytest.mark.filterwarnings("ignore:.*cannot be reached")
@each_format
@pytest.mark.parametrize(
    "activation, works",
    [(Activation.WALK, True), (Activation.USE, False)],
)
def test_lines_start_their_action(activation, works, format, tmp_path):
    lower = Action("Floor_LowerToLowest", tag=5)
    built = Map(
        (
            Area("start", box(0, -128, 200, 128)),
            Area("hall", box(200, -128, 400, 128)),
            Area("barrier", box(400, -128, 500, 128), floor=64, tag=5),
            Area("goal", box(500, -128, 700, 128)),
            ActionLine("start", "hall", lower, Trigger(activation)),
            Opening("barrier", "hall"),
            Opening("barrier", "goal"),
            Thing(ThingType.PLAYER1_START, 64, 0),
        ),
        format=format,
    ).build()

    with Game(built, tmp_path) as game:
        assert game.walk([(600, 0)], tics=300) == works


LOCKED_DOORS = [
    ("RED", "RED_KEYCARD", True),
    ("RED", "RED_SKULL_KEY", True),
    ("RED", "BLUE_KEYCARD", False),
]
LOCKS_FOR_CERTAIN_KEYS = [
    ("BLUE_SKULL_KEY", "BLUE_SKULL_KEY", True),
    ("BLUE_SKULL_KEY", "BLUE_KEYCARD", False),
    ("ALL_COLORS", "RED_KEYCARD", False),
]


@pytest.mark.filterwarnings("ignore:.*key cannot be reached")
@pytest.mark.parametrize(
    "format, lock, key, works",
    [
        *((DOOM, *door) for door in LOCKED_DOORS),
        *((HEXEN, *door) for door in LOCKED_DOORS + LOCKS_FOR_CERTAIN_KEYS),
        *((UDMF, *door) for door in LOCKED_DOORS + LOCKS_FOR_CERTAIN_KEYS),
    ],
)
def test_locked_doors_need_their_key(format, lock, key, works, tmp_path):
    built = Map(
        (
            Area("hall", box(0, -128, 256, 128)),
            Area("vault", box(256, -128, 512, 128)),
            Door("hall", "vault", lock=lock),
            Thing("PLAYER1_START", 64, 0),
            Thing(key, 160, 0),
        ),
        format=format,
    ).build()

    with Game(built, tmp_path) as game:
        assert game.walk([(400, 0)], tics=300) == works


@pytest.mark.parametrize("seed", range(3))
def test_hidden_keys_open_every_door(seed, tmp_path):
    names = ("hall", "red", "blue", "goal")
    rooms = [
        Area(name, box(400 * index, 0, 400 * index + 400, 400))
        for index, name in enumerate(names)
    ]
    built = Map(
        (
            *rooms,
            Door("hall", "red", lock="RED"),
            Door("red", "blue", lock="BLUE"),
            Door("blue", "goal", lock="YELLOW"),
            Thing("PLAYER1_START", 64, 64),
            *(Key(f"{color}_KEYCARD") for color in ("RED", "BLUE", "YELLOW")),
        ),
        bounds=(0, 0, 1600, 400),
        seed=seed,
    ).build()
    keys = [(thing.x, thing.y) for thing in built.data.things[1:]]
    doors = [(400 * index, 200) for index in range(1, 4)]
    way = [
        point
        for key, (x, y) in zip(keys, doors, strict=True)
        for point in (key, (x - 60, y), (x + 60, y))
    ]

    with Game(built, tmp_path) as game:
        assert all(
            game.walk(built.plan.path(game.position, point), tics=1500) for point in way
        )


LOW = Area("low", box(0, -160, 320, 160))
HIGH = Area("high", box(320, -160, 640, 160), 96, 224)
PUSH = Trigger(Activation.PUSH, repeats=True)


@pytest.mark.parametrize(
    "format, lift",
    [
        *((format, Lift("low", "high")) for format in FORMATS),
        *((format, Lift("low", "high", trigger=PUSH)) for format in (HEXEN, UDMF)),
    ],
)
def test_lifts_take_players_up_and_down(format, lift, tmp_path):
    built = Map((LOW, HIGH, lift, Thing("PLAYER1_START", 60, 0)), format=format).build()

    with Game(built, tmp_path) as game:
        for target, height in ((560, 96), (60, 0), (560, 96)):
            assert game.walk([(target, 0)], tics=600)
            assert game.height == height


@pytest.mark.parametrize("size", ["width", "depth"])
@pytest.mark.parametrize("units, fits", [(34, True), (30, False)])
def test_lifts_need_room_for_a_player(size, units, fits, tmp_path):
    lift = Lift("low", "high", **{size: units})
    lifted = Map((LOW, HIGH, lift, Thing("PLAYER1_START", 60, 0)))

    with Game(build_anyway(lifted), tmp_path) as game:
        assert game.walk([(560, 0)], tics=600) == fits
    assert (lifted.problems() == ()) == fits


def build_anyway(broken: Map) -> BuiltMap:
    """The map in spite of its errors."""
    assembly = MapAssembler(broken._site).assemble()
    return BuiltMap(assembly.data, assembly.sector_indices, broken.plan(), broken)


@pytest.mark.parametrize("opening, bottom", [((), 0), ((Opening("lift", "pit"),), -40)])
def test_lifts_start_when_players_step_on_them(opening, bottom, tmp_path):
    pit = Area("pit", box(290, -32, 350, 32), -40, mode="overwrite")
    start = Thing("PLAYER1_START", 560, -96, 180)
    lift = Lift("low", "high", name="lift")
    built = Map((LOW, HIGH, pit, start, lift, *opening)).build()

    with Game(built, tmp_path) as game:
        assert game.walk([(320, -96)], tics=200)
        game.wait(50)
        assert game.height == bottom
        game.wait(200)
        assert game.height == 96


@pytest.mark.parametrize(
    "format, part",
    [
        *((format, Exit("hall", (400, 0))) for format in FORMATS),
        *(
            (format, Switch("hall", (400, 0), action=Action("Exit_Normal")))
            for format in FORMATS
        ),
        (UDMF, Exit("hall", (400, 0), action=Action("Exit_Secret"))),
    ],
)
@pytest.mark.parametrize("x", [60, 480])
def test_exits_end_the_map(format, part, x, tmp_path):
    start = Thing("PLAYER1_START", x, 0)
    built = Map(
        (Area("hall", box(0, -200, 512, 200)), part, start), format=format
    ).build()

    with Game(built, tmp_path) as game:
        game.wait(35)
        assert not game.is_over
        assert not game.walk([(400, 0)], tics=300)
        assert game.is_over and game.reward == 1


@each_format
@pytest.mark.parametrize("uses_switch", [True, False])
def test_switches_open_doors_that_do_not_open_by_hand(format, uses_switch, tmp_path):
    built = Map(
        (
            Area("hall", box(0, -200, 512, 200)),
            Area("vault", box(512, -200, 800, 200)),
            Door("hall", "vault", action=None, tag=7),
            Switch("hall", (256, 150), action=Action("Door_Open", tag=7)),
            Thing("PLAYER1_START", 60, 0),
        ),
        format=format,
    ).build()

    with Game(built, tmp_path) as game:
        if uses_switch:
            assert not game.walk([(256, 60), (256, 150)], tics=200)
        assert game.walk([(256, 0), (700, 0)], tics=400) == uses_switch


@each_format
@pytest.mark.parametrize("one_way", [False, True])
def test_teleporters_take_players_there_and_back(format, one_way, tmp_path):
    built = Map(
        (
            Area("hall", box(0, -128, 320, 128)),
            Area("isle", box(580, -128, 900, 128), 64, 256),
            Teleporter("hall", "isle", (160, 0), (740, 0), one_way=one_way),
            Thing("PLAYER1_START", 60, 0),
        ),
        format=format,
    ).build()

    with Game(built, tmp_path) as game:
        assert not game.walk([(160, 0)], tics=100)
        assert game.position[0] > 580 and game.height == 64
        assert game.walk([(640, 0)], tics=100)
        assert game.walk([(740, 0)], tics=100) == one_way
        assert (game.position[0] > 580) == one_way


@each_format
@pytest.mark.parametrize("bars", [None, "MIDGRATE"])
@pytest.mark.parametrize("sill", [0, 32])
def test_players_shoot_through_windows_but_cannot_pass(format, bars, sill, tmp_path):
    built = Map(
        (
            Area("hall", box(0, -128, 256, 128)),
            Area("yard", box(256, -128, 512, 128)),
            Window("hall", "yard", bars=bars, sill=sill),
            Thing("ExplosiveBarrel", 400, 0),
            Thing("PLAYER1_START", 100, 0),
        ),
        format=format,
    ).build()

    with Game(built, tmp_path, inspect=True) as game:
        assert not game.walk([(400, 0)], tics=70)
        assert game.position[0] < 256
        game.shoot(tics=140)
        assert "ExplosiveBarrel" not in game.objects


@pytest.mark.parametrize(
    "floor, ceiling, fits",
    [
        (MAX_STEP_HEIGHT, 128, True),
        (MAX_STEP_HEIGHT + 1, 128, False),
        (0, PLAYER_HEIGHT, True),
        (0, PLAYER_HEIGHT - 1, False),
    ],
)
def test_player_limits_match_the_engine(floor, ceiling, fits, tmp_path):
    width = 2 * PLAYER_RADIUS + 1
    built = Map(
        (
            Area("hall", box(0, -128, 256, 128)),
            Area("gap", box(256, -16, 384, width - 16)),
            Opening("hall", "gap"),
            Thing("PLAYER1_START", 64, 0),
        ),
        bounds=(0, -256, 512, 256),
    ).build()
    gap = built.sector("gap")
    gap.floor_height, gap.ceiling_height = floor, ceiling

    with Game(built, tmp_path) as game:
        assert game.walk([(350, 0.5)], tics=200) == fits


@pytest.mark.parametrize("opens", [True, False])
def test_swinging_doors_open_by_hand(opens, tmp_path):
    door = SwingingDoor("west", "east", width=96)
    parts = (
        Area("west", box(0, -128, 256, 128)),
        Area("east", box(256, -128, 512, 128)),
        door if opens else replace(door, angle=1),
        Thing("PLAYER1_START", 64, 0),
    )
    with Game(Map(parts).build(), tmp_path) as game:
        game.walk([(210, 0)])
        game.step("USE")
        game.wait(35)
        game.walk([(400, 0)], tics=100)

        assert (game.position[0] > 300) == opens


@pytest.mark.skipif(not acc_runs(), reason="acc does not run here")
def test_scripts_move_walls_by_name(tmp_path):
    parts = (
        Area("hall", box(0, -64, 512, 64)),
        MovingWall("gate", box(240, -64, 272, 64)),
        Script("OPEN", "Delay(70); Polyobj_Move(POLY_GATE, 64, 64, 128);"),
        Thing("PLAYER1_START", 64, 0),
    )
    with Game(Map(parts).build(), tmp_path) as game:
        assert not game.walk([(400, 0)], tics=60)
        game.wait(80)
        assert game.walk([(400, 0)], tics=200)


@pytest.mark.parametrize(
    "part",
    [
        Zone("hall", box(200, -128, 264, 128), enter=LEAVE),
        Zone("hall", box(0, -128, 200, 128), leave=LEAVE),
        Tripwire("hall", (200, -128), (200, 128), action=LEAVE),
    ],
    ids=["enter", "leave", "tripwire"],
)
def test_places_notice_players(part, tmp_path):
    hall = Area("hall", box(0, -128, 512, 128))
    built = Map((hall, part, Thing("PLAYER1_START", 64, 0))).build()

    with Game(built, tmp_path) as game:
        assert game.walk([(170, 0)])
        assert not game.is_over
        game.walk([(260, 0)], tics=60)

        assert game.is_over


@pytest.mark.skipif(not acc_runs(), reason="ACC does not run here")
def test_a_config_loads_the_map_with_its_script_variables(tmp_path):
    code = ScriptCode("global int 5:score;\nscript 1 OPEN { score = 42; }")
    hall = Area("hall", rect(0, 0, 256, 256))
    built = Map((hall, Thing("PLAYER1_START", 0, 0), code)).build()
    built.save(tmp_path / "arena.wad")
    built.save_config(
        tmp_path / "arena.cfg",
        doom_game_path=FREEDOOM,
        window_visible=False,
        episode_timeout=70,
        available_buttons=["ATTACK"],
    )
    game = vizdoom.DoomGame()
    game.load_config(str(tmp_path / "arena.cfg"))
    game.init()

    assert game.get_episode_timeout() == 70
    assert game.get_state().game_variables.tolist() == [100, 42]
    game.close()


def test_an_agent_gets_a_new_maze_in_every_episode():
    episodes = [*play(make_batch(), episodes=2, workers=1)]

    assert len(episodes) == 2
    assert all(reward in (0, 1) for _, reward in episodes)


@pytest.mark.filterwarnings("ignore:.*cannot be reached")
@pytest.mark.parametrize("extra", [{}, {"blockplayers": True}, {"jumpover": True}])
def test_lines_stop_players_as_planned(extra, tmp_path):
    hall = Area("hall", box(0, -128, 256, 128))
    yard = Area("yard", box(256, -128, 512, 128))
    start = Thing("PLAYER1_START", 64, 0)
    built = Map((hall, yard, start, Opening("hall", "yard", extra=extra))).build()

    with Game(built, tmp_path) as game:
        got_there = game.walk([(400, 0)], tics=200)

    assert got_there == ("yard" in built.plan.reachable("PLAYER1_START"))


@pytest.mark.parametrize("activation", [Activation.USE, Activation.USE_THROUGH])
def test_use_can_reach_the_lines_behind(activation, tmp_path):
    hall = Area("hall", box(0, -128, 200, 128))
    porch = Area("porch", box(200, -128, 216, 128))
    goal = Area("goal", box(216, -128, 512, 128))
    light = Action("Light_ChangeToValue", tag=5, value=99)
    panel = ActionLine("hall", "porch", light, Trigger(activation, repeats=True))
    door = Door("porch", "goal", width=64, depth=8)
    start = Thing("PLAYER1_START", 170, 0)
    parts = hall, porch, replace(goal, tag=5), panel, door, start
    built = Map(parts).build()

    with Game(built, tmp_path) as game:
        game.step("USE")
        game.wait(60)
        got_there = game.walk([(400, 0)], tics=100)

    assert got_there == (activation is Activation.USE_THROUGH)


def moves_with_boom(name: str) -> bool:
    """Whether ViZDoom has the action, and a line type of Boom for it."""
    return name in ACTIONS and ACTIONS[name].zdoom_count and name[:4] != "Plat"


@pytest.mark.filterwarnings("ignore::doomgen.MapWarning")
@pytest.mark.parametrize(
    "name", [*filter(moves_with_boom, GENERIC_ACTIONS), "Plat_DownWaitUpStayLip"]
)
def test_boom_moves_areas_like_the_actions_of_zdoom(name, tmp_path):
    options = {"tag": "lift", "speed": 32}
    if name.endswith("Value"):
        options["height"] = 24
    if name == "Door_Raise":
        options["delay"] = 35
    action = Action(name, **options)

    in_boom, in_udmf = (find_heights(action, kind, tmp_path) for kind in (BOOM, UDMF))

    assert in_boom == in_udmf
    assert len(set(in_boom)) > 1


def find_heights(action, format, folder) -> list[tuple[float, float]]:
    """Floor and ceiling of an area several times after players start the action."""
    parts = (
        Area("hall", rect(0, 0, 256, 256), 0, 200),
        Area("lift", rect(0, 256, 256, 256), 40, 136, tag="lift"),
        Area("top", rect(0, 512, 256, 256), 72, 232),
        Openings(),
        Tripwire("hall", (-60, -128), (-60, 128), action=action),
        Thing("PLAYER1_START", -90, 0, 0),
    )
    built = build_anyway(Map(parts, format=format))
    lift = built.sector_indices["lift"]
    heights = []
    with Game(built, folder, inspect=True) as game:
        for _ in range(25):
            game.step("MOVE_FORWARD")
            heights.append(game.heights(lift))
        for _ in range(40):
            game.wait(5)
            heights.append(game.heights(lift))
    return heights


NEIGHBOURS = [Level(Heights(floor, floor), floor + 144) for floor in (-24, 16, 56, 88)]
REST = Level(Heights(32, 32), 144)
STOP_DISTANCE = 8
"""How far from its goal a motion may end, like that of doors."""


def known_motions() -> dict[Action, Motion]:
    """What the checks expect of every action that moves the areas with a tag."""
    options = {"tag": 0, "speed": 64, "height": 12, "delay": 8}
    found = {
        action: find_motion(action)
        for name, kind in ACTIONS.items()
        if kind.zdoom_count and kind.parameters[0] == "tag"
        for action in [
            Action(
                name, **{key: options[key] for key in options if key in kind.parameters}
            )
        ]
    }
    return {
        action: motion
        for action, motion in found.items()
        if motion and not isinstance(motion, MovesAnywhere)
    }


@pytest.mark.skipif(not acc_runs(), reason="needs ACC")
def test_actions_move_areas_as_the_checks_expect(tmp_path):
    motions = known_motions()
    parts = [Area("start", rect(-512, 0, 128, 128)), Thing("PLAYER1_START", -512, 0)]
    calls = []
    for number, action in enumerate(motions, start=1):
        square = rect(number % 10 * 256, number // 10 * 256, 64, 64)
        parts.append(Area(f"{action}", square, 32, 144, tag=number))
        sides = (0, 64), (64, 0), (0, -64), (-64, 0)
        for (x, y), level in zip(sides, NEIGHBOURS, strict=True):
            name, floor = f"{action} {x} {y}", int(level.floor.lowest)
            around = Area(name, translate(square, x, y), floor, int(level.ceiling))
            parts += [around, Opening(f"{action}", name)]
        arguments = ", ".join(map(str, (number, *action.arguments[1:])))
        calls.append(f"{action.name}({arguments});")
    parts.append(Script("OPEN", "\n".join(["Delay(5);", *calls])))
    built = build_anyway(Map(parts))
    seen = defaultdict(set)
    with Game(built, tmp_path, inspect=True) as game:
        for _ in range(120):
            game.wait(1)
            for action in motions:
                seen[action].add(game.heights(built.sector_indices[f"{action}"]))

    for action, motion in motions.items():
        floors, ceilings = zip(*seen[action], strict=True)
        expected = motion.apply(REST, NEIGHBOURS)
        ends = expected.floor.lowest, expected.floor.highest, expected.ceiling
        found = min(floors), max(floors), max(ceilings)
        assert found == pytest.approx(ends, abs=STOP_DISTANCE), action


TARGET = """
actor Target 30003
{
  Health 99999
  Radius 60
  Height 100
  Mass 99999
  +SOLID
  +SHOOTABLE
  States
  {
  Spawn:
    PLAY A -1
    stop
  }
}
"""


@pytest.mark.parametrize("weapon", ["Pistol", "Shotgun", "SuperShotgun", "PlasmaRifle"])
def test_weapons_do_the_damage_of_the_tables(weapon, tmp_path):
    ammo = WEAPONS[weapon].ammo
    built = Map(
        (
            Area("range", rect(0, 0, 512, 512)),
            Thing("PLAYER1_START", 0, 0),
            Thing("Target", 200, 0),
            *([Thing(weapon, 48, 0)] if weapon != "Pistol" else []),
            *(Thing(ammo, 48, 0) for _ in range(8)),
        ),
        resources=Resources(TARGET),
    ).build()

    with Game(built, tmp_path) as game:
        game.walk([(64, 0)], tics=40)
        game.wait(40)
        before = game.ammo
        while game.ammo > before / 3:
            game.shoot(tics=10)
        game.wait(40)
        used = before - game.ammo

        table = WEAPONS[weapon]
        assert game.damage_dealt / used == pytest.approx(
            table.damage / table.used, rel=0.25
        )


@pytest.mark.parametrize("height", [24, 48, 96])
def test_players_walk_up_a_balcony_and_jump_down(height, tmp_path):
    built = Map(
        (
            Area("hall", rect(0, 0, 768, 640), ceiling=192),
            Balcony("hall", height, near=(-380, 0)),
            Thing("PLAYER1_START", 0, 0),
        )
    ).build()

    with Game(built, tmp_path) as game:
        assert game.walk(built.plan.path(game.position, "hall-balcony"))
        assert game.height == height
        assert game.walk([(0, 0)]) and game.height == 0
        assert game.walk([(-336, 0)], tics=150) == (height <= MAX_STEP_HEIGHT)


@pytest.mark.parametrize("gap", [0, 192])
def test_players_get_to_rooms_at_other_heights(gap, tmp_path):
    rooms = RoomGrid(3, 2, 384, gap=gap, climb=48, doors=0.5, height=192)
    parts = rooms, Thing("PLAYER1_START", 0, 0)
    level = Map(parts, seed=3)
    built = level.build()
    floors = {a.name: a.floor for a in level.expanded().parts if isinstance(a, Area)}

    with Game(built, tmp_path) as game:
        for room in rooms.rooms:
            assert game.walk(built.plan.path(game.position, room), tics=2000)
            assert game.height == floors[room]
