"""Building maps from parts with exact, Voronoi and mixed geometry."""

from __future__ import annotations

from dataclasses import replace

import pytest
from shapely.geometry import LineString, MultiLineString, box

from doomgen import (
    Area,
    Corridor,
    Door,
    Exact,
    Group,
    Map,
    Opening,
    Openings,
    Part,
    Stairs,
    Style,
    Thing,
    Void,
    Voronoi,
    Window,
)
from doomgen.wad.file import validate_wad

STYLES = [Exact(), Voronoi()]

HALL = Area("hall", box(-800, -450, 100, 450))
DEPOT = Area("depot", box(100, -350, 900, 350))
VAULT = Area("vault", box(-250, 675, 250, 1025))
CELLAR = Area("cellar", box(-300, -1100, 300, -750), floor=-64)
START = Thing("PLAYER1_START", -600, 0, angle=90)


def make(*parts: Part, **settings) -> Map:
    return Map(parts, bounds=(-1200, -1200, 1200, 1200), **settings)


@pytest.fixture
def base() -> Map:
    return make(
        HALL,
        DEPOT,
        VAULT,
        CELLAR,
        Door("hall", "depot"),
        Corridor("hall", "vault"),
        Stairs("hall", "cellar", steps=3),
        START,
    )


@pytest.mark.parametrize("seed", range(3))
@pytest.mark.parametrize("style", STYLES)
def test_builds_a_valid_wad(base, style, seed, tmp_path):
    path = tmp_path / "map.wad"

    replace(base, geometry=style, seed=seed).build().save(path)

    ok, issues = validate_wad(path)
    assert ok, issues


@pytest.mark.parametrize("style", STYLES)
def test_a_saved_map_builds_the_same(base, style):
    base = replace(base, geometry=style)

    first, second = base.build().data, Map.from_json(base.to_json()).build().data

    assert first.vertices == second.vertices
    assert first.linedefs == second.linedefs
    assert first.sectors == second.sectors
    assert first.things == second.things


def test_seed_changes_voronoi_walls(base):
    base = replace(base, geometry=Voronoi())

    first, second = base.build(), replace(base, seed=1).build()

    assert first.data.vertices != second.data.vertices


@pytest.mark.parametrize("seed", range(5))
@pytest.mark.parametrize("organic", ["hall", "depot"])
def test_mixed_areas_share_the_whole_exact_wall(organic, seed):
    areas = [
        replace(area, geometry=Voronoi() if area.name == organic else None)
        for area in (HALL, DEPOT)
    ]

    built = make(*areas, Opening("hall", "depot"), START, seed=seed).build()

    border = LineString([(100, -350), (100, 350)])
    vertices = built.data.vertices
    ends = [
        (vertices[line.start_vertex], vertices[line.end_vertex])
        for line in built.lines("hall", "depot")
    ]
    wall = MultiLineString([[(a.x, a.y), (b.x, b.y)] for a, b in ends])
    assert wall.buffer(1.5).covers(border)


def test_later_areas_are_cut_out_of_earlier_ones():
    pit = Area("pit", box(-500, -100, -300, 100), floor=-16, special=7)

    built = make(HALL, pit, Opening("hall", "pit"), START).build()

    assert built.plan.region("pit").equals(pit.outline)
    assert built.plan.region("hall").intersection(pit.outline).area == 0


def test_passages_may_come_before_their_areas(base):
    reordered = replace(base, parts=(START, *base.parts[4:7], *base.parts[:4]))

    assert reordered.build().data.linedefs == base.build().data.linedefs


def test_groups_build_like_loose_parts(base):
    grouped = replace(base, parts=(Group(base.parts[:3]), Group(base.parts[3:])))

    assert grouped.build().data.linedefs == base.build().data.linedefs


def test_stairs_climb_evenly(base):
    built = base.build()

    floors = [built.sector(f"hall-cellar/{step}").floor_height for step in (1, 2, 3)]
    assert floors == [-16, -32, -48]


def test_door_starts_closed_with_its_own_style():
    door = Door("hall", "depot", name="gate", style=Style(upper_texture="BIGDOOR7"))

    built = make(HALL, DEPOT, door, START).build()

    assert built.sector("gate").is_closed
    backs = [line.back_sidedef for line in built.lines("hall", "gate")]
    assert {built.data.sidedefs[back].upper_texture for back in backs} == {"BIGDOOR7"}


def test_one_way_drops_are_allowed():
    make(HALL, CELLAR, Corridor("hall", "cellar"), START).build()


def test_thin_rim_around_an_inner_area_stays_walkable():
    pit = Area("pit", box(-780, -430, 80, 430), floor=-16)

    make(
        HALL, VAULT, pit, Opening("hall", "pit"), Corridor("hall", "vault"), START
    ).build()


@pytest.mark.parametrize("name", ["TOOLONGNAME", "map01", ""])
def test_maps_need_a_name_that_fits_in_a_wad(name):
    with pytest.raises(ValueError, match="name: expected a name of up to 8 capitals"):
        make(name=name)


def test_voids_are_cut_out_of_every_area():
    rock = Void(box(0, -100, 200, 100))
    plan = make(rock, HALL, DEPOT, START).plan()

    assert plan.region("hall").area == HALL.outline.area - 100 * 200
    assert plan.region("depot").area == DEPOT.outline.area - 100 * 200
    assert plan.area_at(50, 0) is None


class TestOpenings:
    ROOMS = (
        HALL,
        DEPOT,
        Area("north", box(-800, 450, 900, 700)),
        Area("south", box(-800, -700, 900, -450)),
    )

    def test_all_areas_that_touch_are_joined(self):
        plan = make(*self.ROOMS, Openings(), START).plan()

        assert set(plan.neighbours("hall")) == {"depot", "north", "south"}

    @pytest.mark.parametrize("passage", [Door, Window])
    def test_other_passages_stay(self, passage):
        gap = passage("hall", "depot", name="gap")
        rooms = make(Openings(), *self.ROOMS, gap, START)

        assert "depot" not in rooms.plan().neighbours("hall")
        assert not [problem for problem in rooms.problems() if problem.is_error]

    def test_areas_can_be_chosen(self):
        plan = make(*self.ROOMS, Openings(("hall", "north")), START).plan()

        assert plan.neighbours("hall") == ("north",)
