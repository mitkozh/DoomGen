"""Every mistake in a map is reported, with the part that caused it."""

from __future__ import annotations

import re
from dataclasses import replace

import pytest
from shapely.geometry import box

from doomgen import (
    DOOM,
    Action,
    Activation,
    Area,
    Corridor,
    Door,
    Exit,
    Map,
    MapBuildError,
    MapWarning,
    Opening,
    Reaches,
    Stairs,
    Style,
    SwingingDoor,
    Switch,
    Teleporter,
    Thing,
    ThingFlags,
    Trigger,
    rect,
)
from doomgen.storage import InvalidValue
from tests.test_map import CELLAR, DEPOT, HALL, START, VAULT, make


def found(*parts, errors: bool = True) -> list[str]:
    return [
        f"{problem.part}: {problem.message}"
        for problem in make(*parts).problems()
        if problem.is_error == errors
    ]


def test_a_good_map_has_no_problems():
    assert make(HALL, DEPOT, Opening("hall", "depot"), START).problems() == ()


def test_all_errors_are_reported_at_once():
    broken = make(HALL, Door("hall", "attic"), Thing("UNICORN", 0, 0))

    with pytest.raises(MapBuildError) as caught:
        broken.build()

    assert [problem.part for problem in caught.value.problems] == [
        "Thing UNICORN at (0, 0)",
        "Door hall-attic",
        "Map",
    ]


def test_warnings_do_not_stop_the_build():
    with pytest.warns(MapWarning, match="Area depot: cannot be reached"):
        make(HALL, DEPOT, START).build()


def test_similar_names_are_suggested():
    typos = make(
        replace(HALL, style=Style(wall_texture="STARTAN33")),
        Door("hall", "hal"),
        Thing("PLAYER1_STRT", 0, 0),
    )

    hints = [problem.hint for problem in typos.problems()]

    for suggestion in ("'STARTAN3'", "'hall'", "'PLAYER1_START'"):
        assert f"Did you mean {suggestion}?" in hints


@pytest.mark.parametrize(
    "passage, message",
    [
        (Opening("hall", "vault"), "the areas do not touch"),
        (Door("hall", "vault"), "the areas do not touch"),
        (Door("hall", "hall"), "an area cannot be joined to itself"),
        (Door("hall", "depot", name="vault"), "the name 'vault' is already used"),
        (Corridor("cellar", "hall"), "a step of 64 units is too high to climb"),
        (Stairs("hall", "cellar", steps=1), "a step of 32 units is too high to climb"),
        (Stairs("cellar", "hall", steps=1), "a step of 32 units is too high to climb"),
    ],
)
def test_impossible_passages(passage, message):
    assert found(HALL, DEPOT, VAULT, CELLAR, passage, START) == [
        f"{passage}: {message}"
    ]


def test_stairs_take_as_many_steps_as_fit():
    stairs = Stairs("hall", "cellar", steps=1000)

    [problem] = found(HALL, CELLAR, stairs, START, errors=False)

    assert re.fullmatch(f"{stairs}: only \\d+ of 1000 steps fit", problem)


def test_earlier_walks_lead_through_a_door_that_fills_the_border():
    built = make(
        HALL, DEPOT, Opening("hall", "depot"), Door("hall", "depot", 2000), START
    ).build()

    assert built.plan.neighbours("hall") == ("hall-depot",)
    assert not built.lines("hall", "depot")


def test_blocked_corridor():
    wall = Area("wall", box(-1200, 500, 1200, 600))

    problems = found(HALL, VAULT, wall, Corridor("hall", "vault"), START)

    assert problems == ["Corridor hall-vault: no way through"]


def test_opening_too_narrow_for_a_player():
    nook = Area("nook", box(-900, 430, -800, 600))

    problems = found(HALL, nook, Opening("hall", "nook"), START)

    assert problems == ["Opening hall-nook opening: too narrow for a player"]


def test_problems_are_reported_once():
    door = Door("hall", "depot", trigger=Trigger(Activation.PUSH))
    found = make(HALL, DEPOT, START, door, format=DOOM).problems()
    assert len(found) == len({*found}) == 1


@pytest.mark.parametrize("passage", [Opening("hall", "depot"), Door("hall", "depot")])
def test_headroom_must_fit_a_player(passage):
    fits, low = replace(DEPOT, ceiling=56), replace(DEPOT, ceiling=55)

    assert found(HALL, fits, passage, START) == []
    assert found(HALL, low, passage, START) == [f"{passage}: too low for a player"]


@pytest.mark.parametrize(
    "area, message",
    [
        (HALL, "the name 'hall' is already used"),
        (Area("far", box(5000, 5000, 5100, 5100)), "has no space"),
        (
            Area("flat", box(200, 0, 400, 200), ceiling=-8),
            "the ceiling is below the floor",
        ),
    ],
)
def test_impossible_areas(area, message):
    assert found(HALL, area, START) == [f"{area}: {message}"]


def test_covered_area_has_no_space():
    closet = Area("closet", box(-300, -100, -100, 100))

    assert found(closet, HALL, START) == ["Area closet: has no space"]


def test_unknown_texture_is_a_warning():
    area = replace(HALL, style=Style("FLOOOR9"))

    assert found(area, START, errors=False) == ["Area hall: unknown texture 'FLOOOR9'"]


@pytest.mark.parametrize(
    "x, message",
    [(-790, "is stuck in a wall"), (-1000, "is not in any area")],
)
def test_player_start_needs_space(x, message):
    start = replace(START, x=x)

    assert found(HALL, start) == [f"{start}: {message}"]


def test_things_may_overlap_on_different_skill_levels():
    imp, demon = Thing("IMP", 0, 0), Thing("DEMON", 0, 0)
    overlap = ["Thing DEMON at (0, 0): overlaps Thing IMP at (0, 0)"]

    assert found(HALL, START, imp, demon, errors=False) == overlap
    easy, hard = replace(imp, flags=1), replace(demon, flags=4)
    assert found(HALL, START, easy, hard, errors=False) == []


def test_things_may_be_above_each_other():
    below, above = Thing("IMP", 0, 0), Thing("IMP", 0, 0, height=96)

    assert found(HALL, START, below, above, errors=False) == []
    assert found(HALL, START, below, replace(above, height=40), errors=False)


def test_only_things_that_share_a_game_mode_overlap():
    imp = Thing("IMP", 0, 0, flags=ThingFlags.EASY | ThingFlags.SINGLE)
    demon = Thing("DEMON", 0, 0, flags=ThingFlags.EASY | ThingFlags.COOPERATIVE)

    assert found(HALL, START, imp, demon, errors=False) == []
    assert found(HALL, START, imp, replace(demon, flags=ThingFlags.EASY), errors=False)


def test_areas_up_a_ledge_cannot_be_reached():
    ledge = replace(DEPOT, floor=48)

    problems = found(HALL, ledge, Opening("depot", "hall"), START, errors=False)

    assert problems == ["Area depot: cannot be reached by a player"]


LOW = Area("low", box(100, -350, 900, 350), ceiling=64)
OPEN_LOW = (HALL, LOW, Opening("hall", "low"), START)


@pytest.mark.parametrize(
    "parts, problem",
    [
        (
            (HALL, START, Thing("PLAYER1_START", 0, 0)),
            "Thing PLAYER1_START at (0, 0): "
            "the player already has Thing PLAYER1_START at (-600, 0)",
        ),
        (
            (*OPEN_LOW, Thing("SPIDER_MASTERMIND", 500, 0)),
            "Thing SPIDER_MASTERMIND at (500, 0): cannot move, the ceiling is too low",
        ),
        (
            (HALL, START, Teleporter("hall", "hall 2", end_at=(500, 0)))
            + (replace(DEPOT, name="hall 2"), Thing("TECH_LAMP", 510, 0)),
            "Thing TECH_LAMP at (510, 0): stands where Teleporter hall-hall 2 ends",
        ),
        (
            (HALL, replace(DEPOT, must_reach=False), Exit("depot"), START),
            "Exit depot-exit: players cannot get there",
        ),
    ],
)
def test_what_players_would_only_notice_in_the_game(parts, problem):
    assert found(*parts, errors=False) == [problem]


def test_monsters_that_fit_are_fine():
    assert make(*OPEN_LOW, Thing("DEMON", 500, 0)).problems() == ()


class TestReaches:
    ROOMS = (HALL, DEPOT, Door("hall", "depot", lock="RED"), START)
    HELPER = Thing("PLAYER2_START", 500, 0, tid="helper")

    def test_what_holds_is_no_problem(self):
        parts = (
            *self.ROOMS,
            self.HELPER,
            Reaches("PLAYER1_START", "depot", possible=False),
            Reaches("helper", "depot"),
        )

        assert found(*parts) == []

    @pytest.mark.parametrize(
        "goal, message",
        [
            (Reaches("PLAYER1_START", "depot"), "the player cannot get there"),
            (Reaches("PLAYER1_START", "hall", False), "the player can get there"),
            (Reaches("PLAYER2_START", "hall"), "nobody starts there"),
            (Reaches("PLAYER1_START", "attic"), "there is no area 'attic'"),
        ],
    )
    def test_what_does_not_is_an_error(self, goal, message):
        assert found(*self.ROOMS, goal) == [f"{goal}: {message}"]


def test_actions_for_lines_need_one_with_the_id():
    action = Action("Line_SetBlocking", id="gate", setflags=1)
    [problem] = make(HALL, START, Switch("hall", action=action)).problems()

    assert problem.message == "no line has the name gate in its action"


def test_somebody_has_to_start_alone():
    parts = HALL, Thing("DEATHMATCH_START", 0, 0)

    assert found(*parts, errors=False) == ["Map: nobody can play it alone"]


def test_unknown_names_in_actions_are_reported():
    wake = Switch("hall", action=Action("Thing_Activate", tid="nobody"))
    [problem] = make(HALL, START, wake).problems()

    assert problem.message == "no thing has the name nobody in its action"


def test_a_swinging_door_turns_less_than_a_circle():
    with pytest.raises(InvalidValue, match="angle: expected a number from 1 to 359"):
        SwingingDoor("hall", "depot", angle=-90)


@pytest.mark.parametrize("width, count", [(65000, 0), (66000, 1), (1e9, 1)])
def test_areas_have_to_fit_on_a_map(width, count):
    problems = Map((Area("hall", rect(0, 0, width, 512)), START)).problems()
    messages = [problem.message for problem in problems]

    assert messages == ["goes beyond the edge of the largest map"] * count
