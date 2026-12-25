"""Themes and corners, which change how areas look."""

from __future__ import annotations

import pytest
from shapely.geometry import Polygon, box

from doomgen import (
    CAVES,
    HELL,
    TECH_BASE,
    Area,
    CutCorners,
    Map,
    Maze,
    Obstacles,
    ScatteredThings,
    Stairs,
    Style,
    Theme,
    Thing,
    Zone,
    circle,
    rect,
)
from doomgen.defaults import STEP_TEXTURE
from doomgen.engine import FLATS, TEXTURES

HALL = Area("hall", rect(0, 0, 512, 512))
START = Thing("PLAYER1_START", 0, 0)
LAVA = Theme(floors=("LAVA1",), walls=("ROCK1",), light=(200,))


def test_the_default_look_exists():
    style = Style()

    assert {style.floor_texture, style.ceiling_texture} <= set(FLATS)
    assert style.wall_texture in TEXTURES


class TestThemes:
    @pytest.mark.parametrize("theme", [TECH_BASE, HELL, CAVES])
    def test_every_theme_has_known_textures(self, theme):
        maze = Map((Maze(8, 8), theme, ScatteredThings("PLAYER1_START", "room 0 0")))
        built = maze.build()

        assert maze.problems() == ()
        assert {sector.light_level for sector in built.data.sectors} == {*theme.light}
        assert {sector.floor_texture for sector in built.data.sectors} == {
            *theme.floors
        }

    @pytest.mark.parametrize("theme", [TECH_BASE, HELL, CAVES])
    def test_no_theme_picks_the_default_look(self, theme):
        usual = Style()

        assert usual.floor_texture not in theme.floors
        assert usual.ceiling_texture not in theme.ceilings
        assert usual.wall_texture not in theme.walls
        assert usual.light_level not in theme.light

    def test_unknown_areas_are_reported(self):
        theme = Theme(walls=("ROCK1",), areas="hal")
        [problem] = Map((HALL, START, theme)).problems()

        assert (problem.message, problem.is_error) == ("there is no area 'hal'", False)

    def test_chosen_looks_stay(self):
        attic = Area("attic", rect(900, 0, 256, 512), 64, style=Style("GRASS1"))
        plate = Zone("hall", rect(200, 200, 64, 64), name="plate")
        parts = HALL, attic, Stairs("hall", "attic", name="steps"), plate, START
        built = Map((*parts, LAVA)).build()
        floors = {
            name: built.sector(name).floor_texture
            for name in ("hall", "attic", "steps/1", "plate")
        }

        assert floors == {
            "hall": "LAVA1",
            "attic": "GRASS1",
            "steps/1": STEP_TEXTURE,
            "plate": "LAVA1",
        }
        assert built.sector("attic").light_level == 200

    def test_areas_get_colored_light(self):
        colors = "#ff0000", "#00ff00"
        plan = Map((HALL, START, Theme(light_colors=colors)))._site.plan

        assert plan.config("hall").style.light_color in colors

    def test_themes_can_be_for_some_areas(self):
        other = Area("other", rect(900, 0, 256, 256))
        plan = Map((HALL, other, START, Theme(("LAVA1",), areas="hall")))._site.plan

        assert plan.config("hall").style.floor_texture == "LAVA1"
        assert plan.config("other").style == Style()

    @pytest.mark.parametrize("areas, floor", [((), "MFLR8_1"), (("pillars",), "LAVA1")])
    def test_pieces_of_an_area_look_like_it_unless_a_theme_names_them(
        self, areas, floor
    ):
        themes = Theme(("MFLR8_1",)), Theme(("LAVA1",), areas=areas)
        pillars = Obstacles("hall", 2, 32, name="pillars")
        plan = Map((*themes, HALL, START, pillars))._site.plan

        assert plan.config("hall").style.floor_texture == "MFLR8_1"
        assert plan.config("pillars/1").style.floor_texture == floor


class TestCutCorners:
    def test_only_sharp_corners_are_cut(self):
        dome = Area("dome", circle(2000, 0, 400))
        plan = Map((HALL, dome, START), geometry=CutCorners(64)).plan()

        assert len(plan.region("hall").exterior.coords) == 9
        assert plan.region("hall").bounds == (-256, -256, 256, 256)
        assert plan.region("dome").equals(Map((dome,)).plan().region("dome"))

    def test_inner_corners_stay_as_they_are(self):
        corner = Area("corner", box(0, 0, 512, 512).difference(box(256, 256, 512, 512)))
        region = Map((corner,), geometry=CutCorners(32)).plan().region("corner")

        assert corner.outline.covers(region)
        assert len(region.exterior.coords) == 12

    def test_corners_can_be_listed_twice(self):
        corners = list(HALL.outline.exterior.coords)
        doubled = Area("hall", Polygon([corner for corner in corners for _ in "ab"]))
        plans = [
            Map((hall, START), geometry=CutCorners()).plan() for hall in (HALL, doubled)
        ]

        assert plans[0].region("hall").equals(plans[1].region("hall"))

    def test_rooms_stay_joined(self):
        maze = Map(
            (Maze(5, 5, doors=0.5), ScatteredThings("PLAYER1_START", "room 0 0")),
            geometry=CutCorners(48),
        )

        assert maze.problems() == ()
