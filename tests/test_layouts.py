"""Parts that stand for many rooms or for copies of others."""

from __future__ import annotations

import re
from dataclasses import replace
from itertools import combinations

import networkx as nx
import pytest

from doomgen import (
    BSP,
    MISSION_RULES,
    Action,
    Area,
    AreaGroup,
    AutoPassage,
    CellularAutomaton,
    Corridor,
    Door,
    Exact,
    Exit,
    Grid,
    HubAndSpokes,
    Kruskal,
    Link,
    Map,
    MarkovChain,
    Maze,
    MinimumSpanningTree,
    MissionGraph,
    Opening,
    Openings,
    Prefab,
    RandomRooms,
    Reaches,
    RewriteRule,
    RoomGrid,
    Rooms,
    ScatteredThings,
    Segment,
    SegmentChain,
    Switch,
    Symmetric,
    Thing,
    Tile,
    Void,
    Voronoi,
    WaveFunctionCollapse,
    Wilson,
    Zone,
    circle,
    rect,
)
from doomgen.layouts import RoomLayout
from doomgen.storage import InvalidValue

LAYOUTS = {
    "grid": RoomGrid(3, 3, gap=96, doors=0.5),
    "maze": Maze(4, 4, loops=0.2, doors=0.3),
    "thick maze": Maze(4, 4, gap=16, doors=0.3),
    "lifts": RoomGrid(3, 3, floors=(0, 16, 96), height=256),
    "locked maze": Maze(4, 4, links=Wilson(), locks=("RED", "BLUE", "YELLOW")),
    "bsp": Rooms(rect(0, 0, 2048, 1536), BSP(10), loops=0.3, doors=0.3),
    "round": Rooms(circle(0, 0, 1200), BSP(12), doors=0.3),
    "cells": Rooms(rect(0, 0, 2048, 1536), Voronoi(12), links=Kruskal()),
    "scattered": Rooms(
        rect(0, 0, 2400, 2400),
        RandomRooms(8),
        gap=64,
        links=MinimumSpanningTree(),
        loops=0.2,
        doors=0.3,
        locks=("RED",),
    ),
    "hub": HubAndSpokes(5, doors=0.5, loops=0.5),
    "wheel": HubAndSpokes(8, 1024, gap=0, doors=0.5, loops=0.5),
    "stairs": Rooms(rect(0, 0, 2048, 2048), BSP(8), gap=256, floors=(0, 96)),
}


def populate(layout: RoomLayout, seed: int = 0) -> Map:
    room = "room 0 0" if isinstance(layout, RoomGrid) else "room 0"
    return Map((layout, ScatteredThings("PLAYER1_START", room)), seed=seed)


@pytest.mark.parametrize("seed", range(5))
@pytest.mark.parametrize("name", LAYOUTS)
def test_players_reach_every_room(name, seed):
    layout = populate(LAYOUTS[name], seed)

    assert layout.problems() == ()
    assert layout.plan().reachable("PLAYER1_START") == {*layout.plan().areas}


@pytest.mark.parametrize("seed", range(5))
@pytest.mark.parametrize("name", [name for name, one in LAYOUTS.items() if one.gap])
def test_rooms_with_rough_walls_stay_apart(name, seed):
    layout = populate(replace(LAYOUTS[name], doors=0), seed)
    layout = replace(layout, geometry=Voronoi())

    assert not [str(one) for one in layout.problems() if one.is_error]


def test_saved_layouts_stay_short():
    maze = populate(Maze(8, 8, loops=0.1), seed=3)

    assert len(maze.to_json()) < 1000
    assert Map.from_json(maze.to_json()).expanded() == maze.expanded()
    assert maze.expanded().expanded() == maze.expanded()


class TestMazes:
    @staticmethod
    def passages(maze: Maze, seed: int = 0) -> nx.Graph:
        parts = maze.expand(seed)
        return nx.Graph(
            (part.start, part.end) for part in parts if hasattr(part, "end")
        )

    def test_there_is_one_way_between_any_two_rooms(self):
        first, second = (self.passages(Maze(6, 5), seed) for seed in (1, 2))

        assert nx.is_tree(first) and nx.is_tree(second)
        assert {*first.edges} != {*second.edges}

    def test_loops_add_ways(self):
        assert self.passages(Maze(6, 5, loops=0.2)).size() > 29
        assert self.passages(Maze(6, 5, loops=1)).size() == 49

    def test_rooms_can_be_found(self):
        maze = Maze(4, 3, cell=200, gap=56, at=(100, 0), name="cave")
        plan = populate(Maze(4, 3, cell=200, gap=56, at=(100, 0))).plan()

        assert maze.room(-1, -1) == "cave 3 2"
        assert maze.center(-1, 1) == (868, 256) == plan.center("room 3 1")


@pytest.mark.parametrize("gap", [32, 128])
@pytest.mark.parametrize("spokes", [3, 5, 8, 14])
def test_every_spoke_fits_around_the_smallest_hub(spokes, gap):
    with pytest.raises(InvalidValue, match="hub: needs at least") as error:
        HubAndSpokes(spokes, 1, gap=gap)
    smallest = int(re.search(r"\d+", str(error.value))[0])

    for hub in (smallest, 2 * smallest):
        layout = populate(HubAndSpokes(spokes, hub, gap=gap, loops=1))
        assert layout.problems() == ()


def test_spokes_are_around_the_hub():
    layout = HubAndSpokes(4, 512, 256, at=(100, 0), gap=64)
    rooms = {
        part.name: part.outline for part in layout.expand(0) if hasattr(part, "outline")
    }

    assert rooms["room 0"].bounds == pytest.approx((-156, -256, 356, 256))
    assert rooms["room 1"].bounds == pytest.approx((420, -531, 676, 531), abs=1)
    assert rooms["room 1"].distance(rooms["room 2"]) == pytest.approx(64)


def test_split_rooms_are_not_too_small():
    parts = Rooms(rect(0, 0, 1500, 1200), BSP(50, 256), gap=32).expand(4)
    rooms = [part.outline for part in parts if isinstance(part, Area)]

    assert 4 < len(rooms) < 20
    for left, bottom, right, top in (room.bounds for room in rooms):
        assert min(right - left, top - bottom) >= 256


def test_voronoi_cells_are_as_large_as_rooms():
    rooms = Rooms(rect(0, 0, 2048, 2048), Voronoi()).expand(0)

    assert sum(isinstance(part, Area) for part in rooms) == 8


def test_layouts_without_rooms_are_errors():
    tiny = Rooms(rect(0, 0, 1000, 1000), Voronoi(600))
    messages = [str(problem) for problem in Map((tiny,)).problems()]

    assert any("Rooms: found no space for a room" in message for message in messages)


def test_rooms_stay_in_the_outline_and_apart():
    outline = circle(0, 0, 1000)
    parts = Rooms(outline, Grid(4, 4), gap=64).expand(0)
    rooms = [part.outline for part in parts if isinstance(part, Area)]

    assert all(outline.buffer(1).contains(room) for room in rooms)
    assert min(a.distance(b) for a, b in combinations(rooms, 2)) >= 63


@pytest.mark.parametrize("seed", range(5))
def test_every_lock_keeps_players_out(seed):
    maze = Maze(4, 3, locks=("RED", "BLUE"))
    parts = populate(maze, seed).expanded().parts
    open_only = Map([part for part in parts if not isinstance(part, Door)])

    assert sum(isinstance(part, Door) for part in parts) == 2
    assert len(open_only.plan().reachable("PLAYER1_START")) < 12


class TestSymmetry:
    HUB = Area("hub", circle(0, 0, 400))
    TEAM = (
        Area("base", rect(-900, 0, 400, 400), tag="gate"),
        Corridor("base", "hub", name="path"),
        Door("path", "base"),
        Zone("base", rect(-800, 100, 64, 64), name="flag"),
        Switch("base", (-992, -96), action=Action("Light_ChangeToValue", tag="gate")),
        Thing("PLAYER1_START", -1000, 50),
        Thing("PLAYER2_START", -1000, -50, angle=30),
        Reaches("PLAYER1_START", "hub"),
    )

    @pytest.mark.parametrize("copies", [2, 3, 4])
    def test_every_team_has_the_same(self, copies):
        arena = Map((self.HUB, Symmetric(self.TEAM, copies, shared=("hub",))))
        plan = arena.plan()

        assert arena.problems() == ()
        assert plan.distance("hub", "base 2") == pytest.approx(
            plan.distance("hub", "base"), rel=0.03
        )
        assert plan.reachable(f"PLAYER{2 * copies}_START") >= {"base", "base 2", "hub"}

    def test_copies_are_turned_and_renamed(self):
        copies = Symmetric(self.TEAM, shared=("hub", "gate")).expand(0)
        _, path, door, _, switch, _, start, goal = copies[len(self.TEAM) :]

        assert (path.start, path.end, path.name) == ("base 2", "hub", "path 2")
        assert door.start == "path 2"
        assert switch.at == (992, 96) and switch.action.tag == "gate"
        assert (start.kind, start.x, start.y, start.angle) == (
            "PLAYER4_START",
            1000,
            50,
            210,
        )
        assert goal.start == "PLAYER3_START"

    def test_numbers_stay_and_players_differ(self):
        base = Area("base", rect(-300, 0, 256, 256), tag=3)
        parts = base, Thing("Player1Start", -300, 0), Thing("IMP", -350, 50, tid=5)
        data = Map((Symmetric(parts),)).build().data

        assert [sector.tag for sector in data.sectors] == [3, 3]
        assert [(thing.type, thing.tid) for thing in data.things] == [
            (1, 0),
            (3001, 5),
            (2, 0),
            (3001, 5),
        ]

    def test_a_mirror_keeps_up_and_down(self):
        copies = Symmetric(self.TEAM, mirror=True).expand(0)
        start = copies[-2]

        assert (start.x, start.y, start.angle) == (1000, -50, 150)

    def test_a_mirror_has_two_sides(self):
        with pytest.raises(InvalidValue, match="a mirror needs 2 copies"):
            Symmetric(self.TEAM, 3, mirror=True)

    def test_layouts_can_be_copied(self):
        wing = Maze(3, 2, at=(400, 0), name="wing"), Door("hall", "wing 0 0")
        hall = Area("hall", rect(0, 0, 544, 256))
        start = Thing("PLAYER1_START", 0, 0)
        arena = Map((hall, start, Symmetric(wing, shared=("hall",))), seed=2)

        assert arena.problems() == ()
        assert "wing 2 1 2" in arena.plan().reachable("hall")


class TestPrefabs:
    BOOTH = (
        Area("booth", rect(0, 0, 128, 256), tag="floor"),
        Opening("booth", "hall"),
        Thing("IMP", 32, 0, angle=90, tid="guard"),
    )
    HALL = Area("hall", rect(0, 0, 512, 512))
    START = Thing("PLAYER1_START", 0, 0)

    def test_the_same_parts_are_used_many_times(self):
        booths = [
            Prefab("east", self.BOOTH, (320, 0), shared=("hall",)),
            Prefab("north", self.BOOTH, (0, 320), 90, shared=("hall",)),
        ]
        arena = Map((self.HALL, *booths, self.START))
        built = arena.build()

        assert arena.problems() == ()
        assert built.plan.region("east booth").bounds == (256, -128, 384, 128)
        assert built.plan.region("north booth").bounds == (-128, 256, 128, 384)
        imps = [thing for thing in built.data.things if thing.type == 3001]
        assert [(imp.x, imp.y, imp.angle) for imp in imps] == [
            (352, 0, 90),
            (0, 352, 180),
        ]
        assert arena._site.numbers["TID"].constants.keys() == {
            "TID_EAST_GUARD",
            "TID_NORTH_GUARD",
        }

    def test_prefabs_contain_prefabs(self):
        inner = Prefab("inner", (Area("room", rect(0, 0, 64, 64)),), (100, 0))
        outer = Prefab("outer", (inner,), (0, 100), 90)
        [room] = outer.expand(0)

        assert room.name == "outer inner room"
        assert room.outline.centroid.coords[0] == pytest.approx((0, 200))

    def test_players_keep_their_starts(self):
        [start] = Prefab("spawn", (self.START,), (64, 64)).expand(0)

        assert (start.kind, start.x, start.y) == ("PLAYER1_START", 64, 64)


class TestMissions:
    LINKS = (
        Link("start", "hall"),
        Link("hall", "armory", switch="start"),
        Link("hall", "crypt", lock="RED", key="armory"),
        Link("hall", "goal", lock="BLUE", key="crypt"),
        Link("hall", "garden"),
    )

    @staticmethod
    def make(*links: Link, players: int = 1, **settings) -> Map:
        starts = [
            ScatteredThings(f"PLAYER{number}_START", "start")
            for number in range(1, players + 1)
        ]
        return Map((MissionGraph(links), *starts), **settings)

    @pytest.mark.parametrize("geometry", [Exact(), Voronoi()], ids=["exact", "voronoi"])
    @pytest.mark.parametrize("seed", range(5))
    def test_players_can_solve_it(self, seed, geometry):
        mission = self.make(*self.LINKS, seed=seed, geometry=geometry)

        assert mission.problems() == ()
        assert mission.plan().reachable("PLAYER1_START") >= {
            *MissionGraph(self.LINKS).rooms
        }

    @pytest.mark.parametrize("seed", range(5))
    def test_linked_rooms_are_neighbours(self, seed):
        ring = [Link("start", "a"), Link("a", "b"), Link("b", "c"), Link("c", "start")]
        plan = self.make(*ring, seed=seed).plan()

        assert all(plan.distance(link.start, link.end) == 640 for link in ring)

    def test_keys_behind_their_own_door_are_errors(self):
        links = Link("start", "a", lock="RED", key="a"), Link("a", "goal")
        problems = self.make(*links).problems()

        assert any("there is no area to hide it in" in str(one) for one in problems)

    def test_a_plate_needs_somebody_who_stays(self):
        links = Link("start", "vault", plate="start"), Link("vault", "goal")

        assert self.make(*links, players=2).problems() == ()
        assert "vault" not in self.make(*links).plan().reachable("PLAYER1_START")

    @pytest.mark.parametrize(
        "settings, message",
        [
            ({"lock": "GREEN"}, "has to be one of RED, BLUE, YELLOW"),
            ({"key": "a"}, "needs a lock"),
            ({"lock": "RED", "switch": "a"}, "only one of lock, switch and plate"),
            ({"end": "a"}, "cannot lead to itself"),
        ],
    )
    def test_impossible_links(self, settings, message):
        with pytest.raises(InvalidValue, match=message):
            Link(**{"start": "a", "end": "b", **settings})


def test_doors_close_the_rest_of_an_open_wall():
    room = Area("room", rect(0, 0, 400, 400))
    start = Thing("PLAYER1_START", 0, 0)
    path = Corridor("room", "far", 256, name="path")
    far = Area("far", rect(1200, 0, 400, 400))
    door = Door("path", "room", 64, name="door")
    built = Map((room, far, start, path, door)).build()

    assert not built.lines("room", "path")
    assert built.lines("door", "path")


def test_automatic_passages_fit_the_heights():
    low = Area("low", rect(0, 0, 400, 400))
    high = Area("high", rect(400, 0, 400, 400), 96, 256)
    tower = Area("tower", rect(0, 800, 400, 400), 96, 256)
    parts = low, high, tower, Thing("PLAYER1_START", 0, 0)
    ways = [AutoPassage("low", name, name=f"to {name}") for name in ("high", "tower")]
    plan = Map((*parts, *ways)).plan()

    assert {"to high", "to tower/1"} <= {*plan.areas}
    assert {"high", "tower"} <= plan.reachable("low")


@pytest.mark.parametrize("height", [16, 64, 120, 200, 300])
def test_automatic_passages_climb_any_height(height):
    low = Area("low", rect(0, 0, 400, 400))
    high = Area("high", rect(900, 0, 400, 400), height, height + 128)
    start = Thing("PLAYER1_START", 0, 0)

    assert Map((low, high, start, AutoPassage("low", "high"))).problems() == ()


def test_corridors_go_around_voids():
    rooms = Area("a", rect(0, 0, 256, 256)), Area("b", rect(900, 0, 256, 256))
    gap = Void(rect(450, 0, 100, 300))
    start = Thing("PLAYER1_START", 0, 0)
    found = Map((*rooms, gap, start, Corridor("a", "b", name="path")))

    assert found.problems() == ()
    assert found.plan().region("path").intersection(gap.outline).area == 0


def test_a_split_does_not_depend_on_the_place():
    here, there = (
        Rooms(rect(*at, 2000, 2000), BSP(8), gap=64) for at in ((0, 0), (0.1, 0.3))
    )

    assert len(Map((here,)).plan().areas) == len(Map((there,)).plan().areas)


class TestGrammars:
    START = (Link("start", "goal"),)

    @pytest.mark.parametrize("seed", range(8))
    def test_grown_missions_can_be_solved(self, seed):
        mission = MissionGraph(self.START, rules=MISSION_RULES, steps=10)
        parts = mission, ScatteredThings("PLAYER1_START", "start"), Exit("goal")
        grown = Map(parts, seed=seed)

        assert grown.problems() == ()
        assert sum(isinstance(p, Area) for p in grown.expanded().parts) == 12
        assert Map.from_json(grown.to_json()).expanded() == grown.expanded()

    def test_rules_replace_links_and_name_new_rooms(self):
        longer = RewriteRule((Link("a", "b"),), (Link("a", "x"), Link("x", "b")))
        [mission] = MissionGraph(self.START, rules=(longer,), steps=2).expand(0)

        assert len(mission.links) == 3
        assert {*mission.rooms} == {"start", "x", "x 2", "goal"}
        assert nx.has_path(
            nx.DiGraph((link.start, link.end) for link in mission.links),
            "start",
            "goal",
        )

    def test_a_limit_ends_a_rule(self):
        lock = RewriteRule((Link("a", "b"),), (Link("a", "b", lock="RED"),), limit=1)
        links = Link("start", "hall"), Link("hall", "goal")
        [mission] = MissionGraph(links, rules=(lock,), steps=5).expand(0)

        assert sorted(link.lock or "" for link in mission.links) == ["", "RED"]

    def test_a_rule_cannot_lose_rooms(self):
        with pytest.raises(InvalidValue, match="leaves out b"):
            RewriteRule((Link("a", "b"),), (Link("a", "x"),))


class TestTiles:
    WAY = "way", "", "way", ""
    END = "way", "", "", ""
    HALL = Tile((Area("way", rect(0, 0, 512, 128)),), WAY)
    ROOM = Tile((Area("room", rect(0, 0, 512, 512)),), ("way",) * 4)
    CORNER = Tile(
        (
            Area(
                "way",
                rect(0, 0, 128, 128)
                .union(rect(160, 0, 192, 128))
                .union(rect(0, 160, 128, 192)),
            ),
        ),
        ("way", "way", "", ""),
    )
    START = Tile(
        (Area("room", rect(64, 0, 384, 256)), Thing("PLAYER1_START", 64, 0)),
        END,
        at=(0, 0),
    )
    GOAL = Tile((Area("room", rect(64, 0, 384, 256)), Exit("room")), END, at=(-1, -1))
    TILES = HALL, ROOM, CORNER, START, GOAL, Tile(weight=3)

    @pytest.mark.parametrize("seed", range(8))
    def test_the_goal_can_be_reached(self, seed):
        layout = WaveFunctionCollapse(self.TILES, 5, 4)
        example = Map((layout,), seed=seed)

        assert example.problems() == ()
        assert {"tile 0 0 room", "tile 4 3 room"} <= {*example.plan().areas}
        assert Map.from_json(example.to_json()).expanded() == example.expanded()

    def test_tiles_that_never_fit_are_an_error(self):
        layout = WaveFunctionCollapse((self.HALL,), 3, 3)
        [problem] = [one for one in Map((layout,)).problems() if "tiles" in str(one)]

        assert problem.is_error and "found no tiles that fit" in problem.message

    @pytest.mark.parametrize(
        "tiles, message",
        [
            ((), "needs at least one"),
            ((Tile(at=(3, 0)),), "is not in the grid"),
            ((Tile(at=(0, 0)), Tile(at=(-3, -3))), "at the same place"),
        ],
    )
    def test_impossible_grids(self, tiles, message):
        with pytest.raises(InvalidValue, match=message):
            WaveFunctionCollapse(tiles, 3, 3)


class TestSegments:
    SEGMENTS = {
        "room": Segment((Area("room", rect(0, 0, 512, 384)),)),
        "hall": Segment((Area("hall", rect(0, 0, 256, 128)),), 256),
        "cave": Segment(
            (Area("cave", rect(0, 0, 768, 768), geometry=CellularAutomaton()),), 768
        ),
        "goal": Segment((Area("goal", rect(0, 0, 256, 256)), Exit("goal")), 256),
    }
    ORDER = MarkovChain(
        {"room": {"hall": 1}, "hall": {"room": 1, "cave": 2}, "cave": {"hall": 1}},
        "room",
    )

    @pytest.mark.parametrize("seed", range(5))
    def test_players_get_from_one_to_the_next(self, seed):
        chain = SegmentChain(self.SEGMENTS, self.ORDER, 7, last="goal")
        start = ScatteredThings("PLAYER1_START", "segment 0 room")
        example = Map((chain, start), seed=seed)

        assert example.problems() == ()
        assert example.plan().areas[-1].startswith("segment 7 goal")
        assert Map.from_json(example.to_json()).expanded() == example.expanded()

    def test_players_get_to_higher_segments(self):
        segments = {
            "low": Segment((Area("low", rect(0, 0, 512, 384)),)),
            "high": Segment((Area("high", rect(0, 0, 512, 384), 96, 256),)),
        }
        order = MarkovChain({"low": {"high": 1}, "high": {"low": 1}}, "low")
        start = ScatteredThings("PLAYER1_START", "segment 0 low")

        assert Map((SegmentChain(segments, order, 4), start)).problems() == ()

    def test_unknown_segments_are_errors(self):
        with pytest.raises(InvalidValue, match="has no goal"):
            SegmentChain(
                {"room": self.SEGMENTS["room"]}, MarkovChain({}, "room"), last="goal"
            )


class TestGroups:
    @pytest.mark.parametrize(
        "layout, name",
        [
            (Maze(3, 3, name="maze"), "maze"),
            (Rooms(rect(0, 0, 1600, 1600)), "room"),
            (HubAndSpokes(4), "room"),
            (SegmentChain(TestSegments.SEGMENTS, TestSegments.ORDER, 4), "segment"),
            (WaveFunctionCollapse(TestTiles.TILES, 5, 4), "tile"),
        ],
        ids=lambda value: type(value).__name__,
    )
    def test_the_name_of_a_layout_stands_for_all_its_areas(self, layout, name):
        spread = ScatteredThings("STIMPACK", name, 12)
        plan = Map((layout, spread)).plan()

        found = {
            plan.area_at(thing.x, thing.y)
            for thing in plan._site.things
            if thing.actor.name == "Stimpack"
        }
        assert len(found) > 1
        assert all(area.startswith(name) for area in found)

    def test_areas_can_get_a_name_together(self):
        rooms = Area("a", rect(0, 0, 256, 256)), Area("b", rect(256, 0, 256, 256))
        parts = *rooms, AreaGroup("both", ("a", "b")), Openings("both")
        both = Map((*parts, ScatteredThings("PLAYER1_START", "both")))

        assert both.problems() == ()
        assert both.plan().neighbours("a") == ("b",)
        assert Map.from_json(both.to_json()) == both

    def test_an_area_cannot_be_called_like_a_group(self):
        room = Area("room", rect(5000, 0, 256, 256))
        problems = Map((Maze(2, 2, name="room"), room)).problems()

        assert "the name 'room' is already used" in {one.message for one in problems}

    def test_groups_without_space_are_reported(self):
        empty = Area("a", rect(0, 0, 256, 256)), Void(rect(0, 0, 512, 512))
        parts = *empty, AreaGroup("all", "a"), ScatteredThings("IMP", "all")

        assert "'all' has no space" in {one.message for one in Map(parts).problems()}


class TestHeights:
    def test_rooms_climb_from_one_to_the_next(self):
        grid = RoomGrid(5, 5, floors=(100,), climb=16)
        parts = Map((grid,), seed=1).expanded().parts
        floors = {part.name: part.floor for part in parts if isinstance(part, Area)}

        assert floors[grid.room(0, 0)] == 100
        assert len({*floors.values()}) > 2
        assert all(floor % 16 == 100 % 16 for floor in floors.values())

    def test_players_can_jump_down_drops_only(self):
        maze = Maze(4, 4, climb=48, drops=1, height=256)
        level = Map((maze, Thing("PLAYER1_START", 0, 0)), seed=2)
        drops = [part for part in level.expanded().parts if isinstance(part, Opening)]

        assert level.problems() == ()
        assert drops
        for drop in drops:
            there, back = (
                level.plan().distance(*ends)
                for ends in ((drop.start, drop.end), (drop.end, drop.start))
            )
            assert there < back

    def test_no_drop_leads_around_a_lock(self):
        locked = 0
        for seed in range(12):
            maze = Maze(4, 4, climb=48, drops=1, height=256, locks=("RED",))
            parts = Map((maze,), seed=seed).expanded().parts
            ways = [part for part in parts if isinstance(part, (AutoPassage, Opening))]
            open_ways = nx.Graph((way.start, way.end) for way in ways)
            open_ways.add_nodes_from(maze.rooms)
            for door in parts:
                if isinstance(door, Door):
                    locked += 1
                    assert not nx.has_path(open_ways, door.start, door.end)
        assert locked

    @pytest.mark.parametrize("seed", range(4))
    def test_stairs_can_have_a_locked_door(self, seed):
        rooms = RoomGrid(3, 3, 384, gap=192, climb=64, height=256, locks=("RED",))
        mission = MissionGraph(
            (Link("a", "b", lock="BLUE"), Link("b", "c", switch="b")), climb=64
        )

        for layout, start in ((rooms, "room 0 0"), (mission, "a")):
            level = Map((layout, ScatteredThings("PLAYER1_START", start)), seed=seed)
            assert level.problems() == ()
