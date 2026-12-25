"""Slopes between floors, and floors above floors."""

from __future__ import annotations

import pytest
from shapely.geometry import box

from doomgen import (
    Area,
    Bridge,
    Map,
    Opening,
    Openings,
    Part,
    Ramp,
    Thing,
    Voronoi,
    Zone,
    rect,
)

LOW = Area("low", box(-512, -160, -192, 160))
HIGH = Area("high", box(192, -160, 512, 160), 96, 256)
START = Thing("PLAYER1_START", -400, 0)
WEST = Area("west", box(-512, -160, -192, 160))
PIT = Area("pit", box(-192, -160, 192, 160), -160)
EAST = Area("east", box(192, -160, 512, 160))
CANYON = (WEST, PIT, EAST, Openings(), START)


def problems(*parts: Part) -> list[str]:
    return [problem.message for problem in Map(parts).problems()]


class TestRamps:
    @pytest.mark.parametrize("ends", [("low", "high"), ("high", "low")])
    @pytest.mark.parametrize("geometry", [None, Voronoi(cells=300)])
    def test_players_walk_both_ways(self, ends, geometry):
        high = Area("high", box(192, 300, 512, 620), 96, 256)
        settings = {"geometry": geometry} if geometry else {}
        ramp = Map((LOW, high, Ramp(*ends), START), **settings)

        assert ramp.problems() == ()
        assert "high" in ramp.plan().reachable("low")
        assert "low" in ramp.plan().reachable("high")

    def test_slopes_end_at_level_landings(self):
        built = Map((LOW, HIGH, Ramp("high", "low", name="ramp"), START)).build()

        floors = [
            built.sector(name).floor_height for name in ("ramp/start", "ramp/end")
        ]
        assert floors == [96, 0]
        assert built.plan.region("ramp").bounds == (-176, -64, 176, 64)
        assert len(built.lines("ramp", "ramp/start")) == 1

    @pytest.mark.parametrize("floor, is_steep", [(350, False), (354, True)])
    def test_steep_slopes_are_refused(self, floor, is_steep):
        high = Area("high", HIGH.outline, floor, 512)
        found = problems(LOW, high, Ramp("low", "high"), START)

        assert found == (
            ["no room for a slope that players can climb"] if is_steep else []
        ) or found[1:] == ["cannot be reached by a player"]


class TestBridges:
    BRIDGE = Bridge("pit", rect(0, 0, 384, 64), 0, name="bridge")

    def test_players_cross_the_pit_and_walk_below(self):
        canyon = Map((*CANYON, self.BRIDGE))
        plan = canyon.plan()

        assert canyon.problems() == ()
        assert "east" in plan.reachable("west")
        assert "west" not in plan.reachable("pit")
        assert "east" not in Map(CANYON).plan().reachable("west")

    def test_paths_know_what_is_above(self):
        plan = Map((*CANYON, self.BRIDGE)).plan()

        assert plan.path("west", "east") == [(-352, 0), (352, 0)]
        assert not plan.path("pit", "east")
        assert plan.distance((0, 100), (0, -100)) == 200

    @pytest.mark.parametrize(
        "bridge, message",
        [
            (Bridge("pit", rect(400, 0, 64, 64), 0), "is outside of 'pit'"),
            (Bridge("pit", rect(0, 0, 64, 64), -156), "does not fit"),
            (Bridge("pit", rect(0, 0, 64, 64), 200), "does not fit"),
        ],
    )
    def test_bridges_need_room(self, bridge, message):
        first, *_ = problems(*CANYON, bridge)
        assert message in first


class TestZonesAtPassages:
    def test_the_way_stays_open(self):
        zone = Zone("west", box(-256, -160, -192, 160), name="edge")
        rooms = Map((WEST, EAST, Area("pit", PIT.outline), Openings(), zone, START))
        plan = rooms.plan()

        assert rooms.problems() == ()
        assert plan.neighbours("edge") == ("west", "pit")
        assert plan.neighbours("west") == ("edge",)

    def test_neighbouring_zones_of_two_areas(self):
        zones = [
            Zone("west", box(-256, -64, -192, 64), name="left"),
            Zone("pit", box(-192, -64, -128, 64), name="right"),
        ]
        level = Area("pit", PIT.outline)
        site = Map((WEST, level, Opening("west", "pit"), *zones, START))._site

        assert frozenset(("left", "right")) in site.plan.connections
        assert frozenset(("west", "right")) not in site.plan.connections
