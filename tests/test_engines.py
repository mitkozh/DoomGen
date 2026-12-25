"""Maps for engines that know less than ZDoom."""

from __future__ import annotations

from dataclasses import replace

import pytest

from doomgen import (
    Action,
    Activation,
    Area,
    Bridge,
    Door,
    Engine,
    Exit,
    Key,
    Opening,
    Resources,
    Script,
    Style,
    Switch,
    Thing,
    Trigger,
    Tripwire,
    Window,
    rect,
)
from doomgen.engine.specials import SectorSpecial
from doomgen.engine.things import ALL_SKILLS, ThingFlags
from tests.helpers import acc_runs
from tests.test_map import DEPOT, HALL, START, make

ROOMS = (HALL, DEPOT, START)
LOCKED = (*ROOMS, Door("hall", "depot", lock="RED"), Key("RED"), Exit("depot"))


def problems(engine: Engine, *parts, **settings) -> list[str]:
    checked = make(*parts, engine=engine, **settings).problems()
    return [f"{problem.part}: {problem.message}" for problem in checked]


@pytest.mark.parametrize("engine", Engine)
def test_simple_maps_work_everywhere(engine):
    assert problems(engine, *LOCKED) == []


@pytest.mark.skipif(not acc_runs(), reason="ACC does not run here")
@pytest.mark.parametrize("engine", [Engine.VIZDOOM, Engine.GZDOOM])
def test_zdoom_can_use_everything(engine):
    parts = (*LOCKED, Script("OPEN", "Delay(35);"), Thing("MAP_SPOT", 0, 0))

    assert make(*parts, engine=engine).build().data.behavior


def test_boom_knows_more_than_doom():
    depot = replace(DEPOT, tag="depot")
    lights_on = Switch("hall", action=Action("Light_MaxNeighbor", tag="depot"))
    parts = (HALL, depot, START, Opening("hall", "depot"), lights_on)

    assert problems(Engine.BOOM, *parts) == []
    assert problems(Engine.VANILLA, *parts) == [
        "Switch hall-switch: vanilla has no Light_MaxNeighbor(tag=depot)"
    ]


BOOM_FRICTION = 0x100


@pytest.mark.parametrize(
    "parts, problem",
    [
        (
            [replace(DEPOT, special=BOOM_FRICTION)],
            "Area depot: vanilla has no sector type 256",
        ),
        (
            [replace(DEPOT, special=SectorSpecial.FLICKER, is_secret=True)],
            "Area depot: vanilla has no sector type 145",
        ),
        (
            [DEPOT, Thing("DEMON", 0, 0, flags=ALL_SKILLS | ThingFlags.SINGLE)],
            "Thing DEMON at (0, 0): vanilla has no flag BTF_NOTDEATHMATCH",
        ),
        (
            [
                DEPOT,
                Switch(
                    "hall",
                    action=Action("Exit_Normal"),
                    trigger=Trigger(Activation.USE_THROUGH),
                ),
            ],
            "Switch hall-switch: Doom format has no line type for Exit_Normal",
        ),
    ],
)
def test_vanilla_lacks_what_boom_added(parts, problem):
    parts = [HALL, START, *parts, Opening("hall", "depot")]
    found = problems(Engine.VANILLA, *parts)

    assert any(message.startswith(problem) for message in found)
    assert problems(Engine.BOOM, *parts) == []


def test_unknown_sector_types_are_an_error():
    parts = HALL, START, Opening("hall", "depot")

    assert problems(Engine.VIZDOOM, *parts, replace(DEPOT, special=26)) == [
        "Area depot: vizdoom has no sector type 26"
    ]
    assert problems(Engine.VIZDOOM, *parts, replace(DEPOT, extra={"special": 26})) == []


@pytest.mark.parametrize(
    "part, problem",
    [
        (
            replace(DEPOT, extra={"harminair": True}),
            "Area depot: only GZDoom has harminair",
        ),
        (
            replace(DEPOT, extra={"light_top": 9}),
            "Area depot: only GZDoom has light_top",
        ),
        (
            Thing("PointLight", 0, 0),
            "Thing PointLight at (0, 0): only GZDoom has PointLight",
        ),
        (
            Tripwire("hall", (0, -64), (0, 64), action=Action("Floor_Stop", tag=0)),
            "Tripwire hall-tripwire: only GZDoom has Floor_Stop(tag=0)",
        ),
        (
            Tripwire(
                "hall",
                (0, -64),
                (0, 64),
                action=Action("Floor_LowerToLowest", tag=0, change=1),
            ),
            "Tripwire hall-tripwire: only GZDoom has change of Floor_LowerToLowest",
        ),
    ],
)
def test_vizdoom_lacks_what_gzdoom_added(part, problem):
    parts = [part] if isinstance(part, Area) else [part, DEPOT]

    assert problem in problems(Engine.VIZDOOM, HALL, START, *parts)
    assert problem not in problems(Engine.GZDOOM, HALL, START, *parts)


@pytest.mark.parametrize("engine", [Engine.VIZDOOM, Engine.GZDOOM])
def test_unknown_numbers_of_things_are_reported(engine):
    found = problems(engine, HALL, START, Thing(31999, 0, 0))

    assert "Thing 31999 at (0, 0): no kind of thing has this number" in found


@pytest.mark.parametrize("name, is_known", [("E1M1", True), ("ARENA", False)])
def test_only_zdoom_finds_maps_with_any_name(name, is_known):
    problem = "Map: boom only finds maps with names like MAP01 or E1M1"

    assert (problem in problems(Engine.BOOM, *LOCKED, name=name)) != is_known
    assert problems(Engine.VIZDOOM, *LOCKED, name=name) == []


def test_floors_above_floors_need_zdoom():
    bridge = Bridge("hall", rect(0, 0, 64, 64), 64)
    first, *_ = problems(Engine.BOOM, *ROOMS, bridge)

    assert first.startswith("Bridge hall-bridge: boom has no Sector_Set3DFloor")


@pytest.mark.parametrize(
    "extra, settings, problem",
    [
        (
            Script("OPEN", "Delay(35);"),
            {},
            "Scripts: Boom format has no scripts",
        ),
        (
            Thing("MAP_SPOT", 0, 0),
            {},
            "Thing MAP_SPOT at (0, 0): boom does not know it",
        ),
        (
            Opening("hall", "depot"),
            {"resources": Resources(decorate="actor Dog : Demon {}")},
            "Resources: boom cannot add monsters or textures",
        ),
        (
            replace(DEPOT, name="shed", style=Style(floor_texture="STARTAN3")),
            {},
            "Area shed: 'STARTAN3' is only for walls in boom",
        ),
        (
            replace(DEPOT, name="shed", style=Style(wall_texture="AQF001")),
            {},
            "Area shed: 'AQF001' is only for floors in boom",
        ),
        (
            Window("hall", "depot", bars="AQF001"),
            {},
            "Window hall-depot: 'AQF001' is only for floors in boom",
        ),
    ],
)
def test_what_boom_does_not_know_is_an_error(extra, settings, problem):
    assert problem in problems(Engine.BOOM, HALL, START, extra, DEPOT, **settings)
    assert problem not in problems(Engine.VIZDOOM, HALL, START, extra, DEPOT)
