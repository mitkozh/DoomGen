"""Storeys above each other, which only GZDoom has."""

from __future__ import annotations

import pytest

from doomgen import Area, Elevator, Engine, Exit, Map, Opening, Shaft, Thing, rect
from doomgen.construction.portals import Portal
from doomgen.parts import Part

CELLAR = Area("cellar", rect(0, 0, 512, 256), ceiling=128)
ATTIC = Area("attic", rect(1024, 0, 512, 256), floor=160, ceiling=288)
SHAFT = Shaft("cellar", "attic", (0, 0), (1024, 0))
IN_CELLAR = Thing("PLAYER1_START", -128, 0)
IN_ATTIC = Thing("PLAYER1_START", 896, 0)


def plan(*parts, engine=Engine.GZDOOM):
    return Map((CELLAR, ATTIC, *parts), engine=engine)


def messages(*parts, **options):
    return [str(problem) for problem in plan(*parts, **options).problems()]


@pytest.mark.parametrize(
    "parts",
    [
        (SHAFT, IN_ATTIC, Exit("cellar", (160, 0))),
        (
            Elevator("cellar", "attic", (0, 0), (1024, 0)),
            IN_CELLAR,
            Exit("attic", (1184, 0)),
        ),
    ],
)
def test_players_get_to_the_other_storey(parts):
    assert not messages(*parts)


def test_nobody_climbs_up_a_shaft():
    found = messages(SHAFT, IN_CELLAR)
    assert found == ["Area attic: cannot be reached by a player."]


def test_the_lines_of_a_portal_are_as_far_apart_as_the_storeys():
    data = plan(SHAFT, IN_ATTIC).build().data
    middles = {}
    for line in data.linedefs:
        if line.special == 57:
            start, end = (
                data.vertices[line.start_vertex],
                data.vertices[line.end_vertex],
            )
            middle = (start.x + end.x) / 2, (start.y + end.y) / 2
            middles[line.args[2], line.args[3]] = middle

    for plane, shift in ((1, 1024), (0, -1024)):
        (x, y), (other_x, other_y) = middles[plane, 0], middles[plane, 1]
        assert (other_x - x, other_y - y) == (shift, 0)


@pytest.mark.parametrize("engine", [Engine.VIZDOOM, Engine.BOOM, Engine.VANILLA])
def test_other_engines_have_no_storeys(engine):
    found = messages(SHAFT, IN_ATTIC, engine=engine)
    assert "Shaft cellar-attic: only GZDoom has storeys above each other." in found


def test_the_upper_storey_has_to_be_above_the_lower_one():
    (found,) = [
        message
        for message in messages(Shaft("attic", "cellar"), IN_ATTIC)
        if "Shaft" in message
    ]
    assert "'cellar' is not above 'attic'" in found


@pytest.mark.parametrize("kind", [Shaft, Elevator])
def test_players_have_to_fit(kind):
    small = kind("cellar", "attic", (0, 0), (1024, 0), size=16)
    found = messages(small, IN_ATTIC)
    assert any("too small for a player" in message for message in found)


def test_shafts_have_to_agree_about_the_storeys():
    good = Shaft("cellar", "attic", (128, 0), (1152, 0))
    askew = Shaft("cellar", "attic", (128, 0), (1152, 64))
    assert not messages(SHAFT, good, IN_ATTIC)

    (found,) = messages(SHAFT, askew, IN_ATTIC)
    assert "cellar-attic 2: does not go straight up" in found
    assert "(1024, 0)" in found


def test_a_shaft_can_go_through_many_storeys():
    class Tower(Part):
        """Joins three areas, of which the middle one has a portal at both ends."""

        def populate(self, site):
            for lower, upper in (("one", "two"), ("two", "three")):
                site.closets.append(Portal(self, lower, upper, (512, 0)))

    storeys = [
        Area(name, rect(512 * floor, 0, 256, 256), floor=128 * floor, ceiling=128 * top)
        for name, floor, top in (("one", 0, 1), ("two", 1, 2), ("three", 2, 4))
    ]
    areas = Map((*storeys, Tower()), engine=Engine.GZDOOM).plan().describe()["areas"]

    assert [area["floors"] for area in areas.values()] == [[0], [0], [0]]


def test_shafts_only_join_different_storeys():
    ledge = Area("ledge", rect(512, 0, 512, 256), ceiling=288)
    rest = Opening("cellar", "ledge"), Opening("ledge", "attic")
    found = messages(ledge, *rest, SHAFT, IN_ATTIC)
    assert any("both ends are in the same storey" in message for message in found)
