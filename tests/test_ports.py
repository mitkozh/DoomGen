"""Maps in the other engines that they can be made for, if these are installed."""

from __future__ import annotations

from dataclasses import replace

import pytest

pytest.importorskip("vizdoom", reason="its game data is needed")

from doomgen import (  # noqa: E402
    Action,
    Area,
    Conveyor,
    Door,
    Elevator,
    Engine,
    Exit,
    Map,
    Opening,
    Resources,
    Shaft,
    Thing,
    Tripwire,
    Water,
    rect,
)
from tests.engine import FREEDOOM  # noqa: E402
from tests.ports import PORTS, GZDoom, Move, PrBoom  # noqa: E402

HALL = Area("hall", rect(0, 0, 256, 256))
YARD = Area("yard", rect(256, 0, 256, 256))
START = Thing("PLAYER1_START", -64, 0, angle=0)
GENERALIZED = range(0x2F80, 0x8000)
OPEN_AND_LEAVE = [(Move.RUN, 25), (Move.USE, 2), (Move.WAIT, 100), (Move.RUN, 150)]


def map_with(*parts, engine):
    return Map((HALL, START, Exit("yard", (336, 0)), *parts), engine=engine).build()


def needs(port):
    is_missing = not port.is_installed
    marks = [pytest.mark.skipif(is_missing, reason=f"needs {port.program}")]
    if port.opens_window:
        marks.append(pytest.mark.window)
    return pytest.param(port, marks=marks, id=port.engine)


@pytest.mark.filterwarnings("ignore::doomgen.MapWarning")
@pytest.mark.parametrize("port", map(needs, PORTS))
@pytest.mark.parametrize("lock", [None, "RED"])
def test_only_doors_without_a_lock_open(port, lock, tmp_path):
    built = map_with(YARD, Door("hall", "yard", lock=lock), engine=port.engine)

    assert port.finishes(built, OPEN_AND_LEAVE, FREEDOOM, tmp_path) is (lock is None)


def behind(action, **gate):
    """A way to the yard that opens when players cross a line in the hall."""
    return [
        Area("gate", rect(160, 0, 64, 256), tag="gate", **gate),
        Opening("hall", "gate"),
        Opening("gate", "yard"),
        Tripwire("hall", (0, -128), (0, 128), action=action),
    ]


@pytest.mark.parametrize("port", [needs(PrBoom()), needs(GZDoom())])
@pytest.mark.parametrize("angle", [0, 180])
def test_conveyors_carry_who_stands_still(port, angle, tmp_path):
    parts = YARD, Opening("hall", "yard"), Conveyor("hall", angle), Conveyor("yard", 0)
    built = map_with(*parts, engine=port.engine)

    found = port.finishes(built, [(Move.WAIT, 300)], FREEDOOM, tmp_path)
    assert found is (angle == 0)


@pytest.mark.parametrize("port", [needs(PrBoom()), needs(GZDoom())])
def test_players_walk_through_water(port, tmp_path):
    parts = YARD, Opening("hall", "yard"), Water("hall", 32), Water("yard", 32)
    built = map_with(*parts, engine=port.engine)

    assert port.finishes(built, [(Move.RUN, 150)], FREEDOOM, tmp_path)


@pytest.mark.parametrize("port", [needs(GZDoom())])
def test_gzdoom_reads_archives_with_zscript(port, tmp_path):
    crate = """version "4.10"
    class Crate : Actor {
        Default { Radius 16; Height 32; +SOLID; }
        States { Spawn: CEYE A -1; Stop; }
        override void PostBeginPlay() { Console.Printf("the crate is here"); }
    }"""
    numbers = "DoomEdNums { 30001 = Crate }"
    resources = Resources(zscript=crate, lumps={"MAPINFO": numbers})
    parts = HALL, START, Thing("Crate", 0, 0)
    built = Map(parts, engine=port.engine, resources=resources).build()

    log = port.play(built, [(Move.WAIT, 10)], FREEDOOM, tmp_path, "map.pk3")
    assert "the crate is here" in log


CELLAR = Area("cellar", rect(0, 0, 512, 256), ceiling=128)
ATTIC = Area("attic", rect(1024, 0, 512, 256), floor=160, ceiling=288)


@pytest.mark.filterwarnings("ignore::doomgen.MapWarning")
@pytest.mark.parametrize("port", [needs(GZDoom())])
@pytest.mark.parametrize("kind", [Shaft, Elevator])
@pytest.mark.parametrize("start, end", [("cellar", "attic"), ("attic", "cellar")])
def test_gzdoom_plays_storeys_above_each_other(port, kind, start, end, tmp_path):
    middle = {"cellar": 0, "attic": 1024}
    parts = (
        *(CELLAR, ATTIC, kind("cellar", "attic", (0, 0), (1024, 0), 128)),
        Thing("PLAYER1_START", middle[start] - 128, 0),
        Exit(end, (middle[end] + 160, 0)),
    )
    built = Map(parts, engine=port.engine).build()
    get_on = [(Move.RUN, 8), (Move.WAIT, 80)]
    if start == "cellar":
        call = [(Move.RUN, 20), (Move.USE, 5), (Move.WAIT, 60)]
        get_on = [*call, (Move.RUN, 5), (Move.WAIT, 200)]
    moves = [*get_on, (Move.RUN, 100)]

    can_leave = kind is Elevator or start == "attic"
    assert port.finishes(built, moves, FREEDOOM, tmp_path) is can_leave


@pytest.mark.parametrize("port", [needs(PrBoom())])
@pytest.mark.parametrize(
    "parts",
    [
        [Door("hall", "yard", action=Action("Door_Raise", speed=128, delay=300))],
        behind(Action("Door_Open", tag="gate", speed=128), ceiling=0),
        behind(Action("Floor_LowerToLowest", tag="gate", speed=64), floor=96),
    ],
    ids=["door-by-hand", "door-from-afar", "floor"],
)
def test_boom_plays_generalized_line_types(port, parts, tmp_path):
    built = map_with(YARD, *parts, engine=Engine.BOOM)

    assert any(line.special in GENERALIZED for line in built.data.linedefs)
    assert port.finishes(built, OPEN_AND_LEAVE, FREEDOOM, tmp_path)


@pytest.mark.parametrize("port", [needs(GZDoom())])
def test_gzdoom_knows_its_own_fields(port, tmp_path):
    yard = replace(YARD, extra={"harminair": True, "frictionfactor": 0.5})
    built = map_with(yard, Opening("hall", "yard"), engine=Engine.GZDOOM)

    log = port.play(built, [], FREEDOOM, tmp_path)

    assert "MAP01 - " in log
    assert "Unknown UDMF" not in log
