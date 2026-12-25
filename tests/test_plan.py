"""Questions about a map that has not been written yet."""

from __future__ import annotations

import math
from dataclasses import replace

import networkx as nx
import pytest
from shapely.geometry import LineString, Point, Polygon, box

from doomgen import (
    Area,
    Bridge,
    Door,
    Map,
    MapPlan,
    Obstacles,
    Opening,
    Openings,
    Style,
    Switch,
    Teleporter,
    Thing,
    Voronoi,
    Window,
    circle,
    rect,
)
from doomgen.engine.actions import Action
from doomgen.problems import UnknownName
from tests.test_map import CELLAR, DEPOT, HALL, START, make

DOORWAY = Door("hall", "depot", name="gate")
ISLE = Area("isle", box(-1100, 700, -700, 1100))
PORTAL = Teleporter("hall", "isle", (-700, 300), (-900, 900))


def plan(*parts, **settings) -> MapPlan:
    return make(HALL, DEPOT, *parts, START, **settings).plan()


class TestAreas:
    def test_names_include_the_spaces_between_areas(self):
        assert set(plan(DOORWAY).areas) == {"hall", "depot", "gate"}

    def test_centers_are_inside(self):
        horseshoe = Polygon(
            [(-500, 600), (500, 600), (500, 1000), (400, 1000)]
            + [(400, 700), (-400, 700), (-400, 1000), (-500, 1000)]
        )
        found = plan(Area("bay", horseshoe))

        assert found.center("hall") == (-350, 0)
        assert found.area_at(*found.center("bay")) == "bay"

    def test_areas_touch_with_or_without_a_way(self):
        assert plan().touch("hall", "depot")
        assert plan().neighbours("hall") == ()
        assert plan(DOORWAY).neighbours("hall") == ("gate",)

    @pytest.mark.parametrize("ask", ["region", "center", "neighbours", "reachable"])
    def test_unknown_names_come_with_a_hint(self, ask):
        with pytest.raises(UnknownName) as caught:
            getattr(plan(), ask)("depto")
        assert "depot" in caught.value.hint


class TestWalking:
    def test_paths_lead_through_doors(self):
        found = plan(DOORWAY)

        path = found.path("PLAYER1_START", "depot")

        assert path[0] == (START.x, START.y) and path[-1] == found.center("depot")
        assert LineString(path).intersects(found.region("gate"))
        assert found.distance("PLAYER1_START", "depot") == pytest.approx(
            LineString(path).length
        )

    def test_there_is_no_path_through_a_wall(self):
        assert plan().path("hall", "depot") == []
        assert plan().distance("hall", "depot") == math.inf

    def test_paths_go_around_corners(self):
        wall = Area("wall", box(-400, -200, -300, 450), 128, must_reach=False)
        start, end = (-600, 200), (-100, 200)

        around = plan(wall).path(start, end)

        assert len(around) == 4
        assert LineString(around).distance(wall.outline) >= 16

    @pytest.mark.parametrize("angle", range(0, 360, 40))
    def test_walks_through_wide_rooms_are_straight(self, angle):
        turn = math.radians(angle)
        end = 700 * math.cos(turn), 700 * math.sin(turn)
        start = Thing("PLAYER1_START", 0, 0)
        found = Map((Area("dome", circle(0, 0, 800)), start)).plan()

        assert found.distance((0, 0), end) == pytest.approx(700, rel=0.01)

    def test_teleporters_are_no_detour(self):
        found = plan(ISLE, PORTAL)

        way = found.distance("PLAYER1_START", "isle")

        assert 0 < way < 1000
        assert found.path("PLAYER1_START", "isle")[-1] == found.center("isle")

    def test_ledges_can_be_jumped_down_only(self):
        ledge = plan(Opening("hall", "depot"), replace(CELLAR, name="low"))
        assert ledge.neighbours("hall") == ("depot",)
        drop = make(HALL, replace(DEPOT, floor=-64), Opening("hall", "depot"), START)

        assert drop.plan().distance("hall", "depot") < math.inf
        assert drop.plan().distance("depot", "hall") == math.inf

    def test_paths_lead_onto_bridges(self):
        pit = Area("pit", rect(300, 0, 400, 400), -128, 128)
        near, far = (
            Area("near", rect(0, 0, 200, 400)),
            Area("far", rect(600, 0, 200, 400)),
        )
        bridge = Bridge("pit", rect(300, 0, 400, 64), 0, name="bridge")
        start = Thing("PLAYER1_START", 0, 0)
        found = Map((near, pit, far, bridge, start, Openings())).plan()

        assert found.distance("PLAYER1_START", "bridge") == pytest.approx(300, abs=2)
        assert found.distance("bridge", "far") == pytest.approx(300, abs=2)

    def test_covered_areas_have_no_center(self):
        found = make(Area("closet", rect(-300, 0, 64, 64)), HALL, START).plan()

        with pytest.raises(ValueError, match="'closet' has no space"):
            found.center("closet")


class TestReachability:
    LOCKED = Door("hall", "depot", action=None, tag="gate")
    OPENER = Switch("hall", (-350, 400), action=Action("Door_Open", tag="gate"))

    def test_players_use_what_they_find(self):
        assert "depot" not in plan(self.LOCKED).reachable("PLAYER1_START")
        assert "depot" in plan(self.LOCKED, self.OPENER).reachable("PLAYER1_START")

    def test_players_can_be_told_apart(self):
        other = Thing("PLAYER2_START", 500, 0, tid="helper")
        found = plan(self.LOCKED, other)

        assert found.reachable("PLAYER1_START") == {"hall"}
        assert found.reachable("helper") == {"depot"}

    def test_starts_for_deathmatch_only_count_alone(self):
        fighter = Thing("DEATHMATCH_START", 500, 0)

        assert plan(fighter)._site.starts == [(-600, 0)]
        assert make(HALL, DEPOT, fighter).plan()._site.starts == [(500, 0)]

    def test_other_things_have_no_ways(self):
        with pytest.raises(ValueError, match="'IMP' is not a player start"):
            plan(Thing("IMP", 500, 0)).reachable("IMP")


class TestSight:
    def test_walls_and_closed_doors_hide_players(self):
        assert not plan().can_see((-100, 0), (300, 0))
        assert not plan(DOORWAY).can_see((-100, 0), (300, 0))
        assert plan(Opening("hall", "depot")).can_see((-100, 0), (300, 0))

    def test_windows_show_what_is_behind_them(self):
        found = plan(Window("hall", "depot"))

        assert found.can_see((-100, 0), (300, 0))
        assert not found.can_see((-100, 400), (300, 300))

    def test_lines_can_block_the_view(self):
        view = "PLAYER1_START", "depot"
        opening = Opening("hall", "depot")

        assert plan(opening).can_see(*view)
        assert not plan(replace(opening, extra={"blocksight": True})).can_see(*view)

    @pytest.mark.parametrize("height, is_hidden", [(24, False), (100, True)])
    def test_players_look_over_low_obstacles(self, height, is_hidden):
        crate = Area("crate", box(-400, -64, -300, 64), height, must_reach=False)
        found = plan(crate, Opening("hall", "crate"))

        assert found.can_see((-600, 0), (0, 0)) != is_hidden

    @pytest.mark.parametrize(
        "floor, thickness, is_hidden",
        [(60, 60, True), (60, 20, False), (120, 20, False)],
    )
    def test_players_look_over_and_under_bridges(self, floor, thickness, is_hidden):
        bridge = Bridge("hall", box(-400, -200, -200, 200), floor, thickness)

        assert plan(bridge).can_see((-600, 0), (0, 0)) != is_hidden
        assert plan(bridge).can_see((-600, 300), (0, 300))


class TestSpots:
    def test_spots_are_free(self):
        found = plan(Obstacles("hall", 5), Thing("IMP", -300, 0))

        spots = found.spots("hall", 20, spacing=64)

        assert len(spots) == 20
        assert all(found.area_at(*spot) == "hall" for spot in spots)
        assert all(
            found.region("hall").boundary.distance(Point(s)) >= 16 for s in spots
        )

    def test_the_same_question_has_the_same_answer(self):
        assert plan(seed=3).spots("hall", 4) == plan(seed=3).spots("hall", 4)
        assert plan(seed=3).spots("hall", 4) != plan(seed=4).spots("hall", 4)
        assert plan().spots("hall", 4) != plan().spots("hall", 4, key="goals")

    def test_pairs_are_far_apart_on_foot(self):
        found = plan()

        pairs = found.spawn_pairs("hall", 5, min_distance=500)

        assert len(pairs) == 5
        assert len({spot for pair in pairs for spot in pair}) == 10
        assert all(found.distance(*pair) >= 500 for pair in pairs)


@pytest.mark.parametrize("geometry", [None, Voronoi()])
def test_graph_edges_can_be_walked(geometry):
    hall = replace(HALL, geometry=geometry, style=Style(light_level=200))
    found = make(hall, DEPOT, DOORWAY, START).plan()

    graph = found.nav_graph(spacing=96)

    floor = (
        found.region("hall").union(found.region("depot")).union(found.region("gate"))
    )
    assert nx.is_connected(graph)
    assert {area for _, area in graph.nodes(data="area")} == {"hall", "depot", "gate"}
    for start, end in graph.edges:
        ends = [graph.nodes[node]["position"] for node in (start, end)]
        assert floor.buffer(1).covers(LineString(ends))
