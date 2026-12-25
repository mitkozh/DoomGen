"""Teleporters between areas."""

from __future__ import annotations

from dataclasses import replace

import pytest
from shapely.geometry import box

from doomgen import (
    UDMF,
    Action,
    Area,
    Door,
    Exit,
    Key,
    Map,
    Part,
    Teleporter,
    Thing,
    Voronoi,
)

HALL = Area("hall", box(0, -128, 256, 128))
ISLE = Area("isle", box(600, -128, 856, 128), 64, 256)
START = Thing("PLAYER1_START", 32, 0)
BOUNDS = (0, -300, 900, 300)
LOWER = Action("Floor_LowerToLowest", tag=255)


def make(*parts: Part, start: Thing = START, **settings) -> Map:
    return Map((HALL, ISLE, start, *parts), bounds=BOUNDS, **settings)


def problems(*parts: Part, **settings) -> list[str]:
    return [str(problem) for problem in make(*parts, **settings).problems()]


@pytest.mark.parametrize("geometry", [None, Voronoi(cells=200)])
def test_both_spots_lead_to_each_other(geometry):
    settings = {"geometry": geometry} if geometry else {}
    built = make(Teleporter("hall", "isle"), **settings).build()

    spots = [built.sector("hall-isle/start"), built.sector("hall-isle/end")]
    assert [spot.floor_height for spot in spots] == [0, 64]
    assert {spot.floor_texture for spot in spots} == {"GATE3"}
    ways = [("hall", "start", spots[1]), ("isle", "end", spots[0])]
    for area, end, target in ways:
        lines = built.lines(area, f"hall-isle/{end}")
        fronts = {built.data.sidedefs[line.front_sidedef].sector for line in lines}
        assert {(line.special, line.tag) for line in lines} == {(97, target.tag)}
        assert fronts == {built.sector_indices[area]}


def test_one_way_teleporters_do_not_lead_back():
    built = make(Teleporter("hall", "isle", one_way=True)).build()

    assert {line.special for line in built.lines("isle", "hall-isle/end")} == {0}
    assert built.sector("hall-isle/end").floor_texture == "GATE4"


def test_silent_teleporters_keep_the_view():
    built = make(Teleporter("hall", "isle", is_silent=True)).build()
    [line, *_] = built.lines("hall", "hall-isle/start")

    assert line.special == 208


def test_players_arrive_in_the_middle_of_a_spot_and_face_the_area():
    teleporter = Teleporter("hall", "isle", (200, 80), (640, 0))
    [*_, start, end] = make(teleporter).build().data.things

    assert (start.x, start.y, end.x, end.y) == (200, 80, 640, 0)
    assert (start.angle, end.angle) == (228, 0)


@pytest.mark.parametrize("one_way", [False, True])
@pytest.mark.parametrize("x, name", [(32, "hall"), (620, "isle")])
def test_players_are_expected_where_teleporters_lead(one_way, x, name):
    teleporter = Teleporter("hall", "isle", one_way=one_way)
    whole = make(teleporter, start=replace(START, x=x))

    reached = whole.plan().reachable("PLAYER1_START") & {"hall", "isle"}
    assert reached == ({"isle"} if one_way and name == "isle" else {"hall", "isle"})


def test_keys_are_hidden_where_teleporters_lead():
    vault = Area("vault", box(0, 128, 256, 300))
    parts = vault, Door("hall", "vault", lock="RED"), Teleporter("hall", "isle")
    built = make(*parts, Key("RED_KEYCARD")).build()
    assert built.data.things[-1].x > 600


def test_every_teleporter_has_its_own_tags():
    names = ("one", "two", "three")
    parts = [Teleporter("hall", "isle", size=32, name=name) for name in names]
    built = make(*parts, Exit("hall", size=32, action=LOWER), format=UDMF).build()

    tags = [sector.tag for sector in built.data.sectors if sector.tag]
    assert len(tags) == len({*tags}) == 6
    assert max(tags) <= 255


@pytest.mark.parametrize(
    "part, message",
    [
        (Teleporter("hall", "isl"), "Did you mean 'isle'?"),
        (Teleporter("hall", "hall"), "an area cannot be joined to itself"),
        (Teleporter("hall", "isle", (0, 0)), "does not fit in 'hall'"),
        (Teleporter("hall", "isle", None, (0, 0)), "does not fit in 'isle'"),
    ],
)
def test_mistakes_are_reported(part, message):
    assert message in problems(part)[0]


def test_round_trip_is_lossless():
    saved = make(Teleporter("hall", "isle", (128, 0), one_way=True))
    assert Map.from_json(saved.to_json()) == saved


def test_descriptions_say_where_they_lead():
    built = make(Teleporter("hall", "isle", one_way=True)).build()

    assert built.plan.describe()["jumps"] == [["hall-isle/start", "hall-isle/end"]]
