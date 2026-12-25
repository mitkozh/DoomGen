"""Lifts between floors at different heights."""

from __future__ import annotations

from dataclasses import replace

import pytest
from shapely.geometry import box

from doomgen import (
    UDMF,
    Action,
    Activation,
    Area,
    Lift,
    Map,
    Opening,
    Part,
    Style,
    Switch,
    Thing,
    Trigger,
    Voronoi,
)
from doomgen.engine.limits import PLAYER_HEIGHT
from doomgen.engine.specials import LinedefFlags

LOW = Area("low", box(0, -160, 320, 160))
HIGH = Area("high", box(320, -160, 640, 160), 96, 224)
PIT = Area("pit", box(290, -32, 350, 32), -40, mode="overwrite")
START = Thing("PLAYER1_START", 60, 0)
FAST = Action("Plat_DownWaitUpStayLip", speed=64)


def make(
    *parts: Part, low: Area = LOW, high: Area = HIGH, start: Thing = START, **settings
) -> Map:
    return Map((low, high, start, *parts), bounds=(0, -200, 640, 200), **settings)


def problems(*parts: Part, **settings) -> list[str]:
    return [str(problem) for problem in make(*parts, **settings).problems()]


@pytest.mark.parametrize("ends", [("low", "high"), ("high", "low")])
@pytest.mark.parametrize("geometry", [None, Voronoi(cells=200)])
def test_lines_lead_onto_the_platform(ends, geometry):
    settings = {"geometry": geometry} if geometry else {}
    built = make(Lift(*ends, name="lift"), **settings).build()

    for area, line_type in (("low", 62), ("high", 88)):
        lines = built.lines(area, "lift")
        behind = {built.data.sidedefs[line.back_sidedef].sector for line in lines}
        assert {line.special for line in lines} == {line_type}
        assert [built.data.sectors[index].floor_height for index in behind] == [96]


def test_the_platform_starts_at_the_top_with_room_above():
    built = make(Lift("low", "high", name="lift")).build()
    platform = built.sector("lift")

    assert (platform.floor_height, platform.ceiling_height) == (96, 224)


@pytest.mark.parametrize("start", ["low", "high"])
def test_players_get_both_ways(start):
    thing = replace(START, x=60 if start == "low" else 580)
    plan = Map((LOW, HIGH, thing, Lift("low", "high"))).plan()

    assert plan.reachable("PLAYER1_START") == {*plan.areas}


@pytest.mark.parametrize(
    "lift, message",
    [
        (Lift("low", "high", floor=48), "a step of 48 units is too high"),
        (Lift("low", "high", ceiling=140), "too low for a player"),
        (Lift("low", "high", width=24), "too small for a player"),
        (Lift("low", "high", depth=24), "too small for a player"),
        (Lift("low", "high", action=None), "a step of 96 units is too high"),
    ],
)
def test_lifts_that_do_not_work_are_reported(lift, message):
    first, *others = problems(lift)
    assert first.startswith(f"Lift low-high: {message}")
    assert first not in others


def test_lifts_need_different_heights():
    level = replace(HIGH, floor=LOW.floor)
    assert problems(Lift("low", "high"), high=level)[0] == (
        "Lift low-high: both floors are at the same height. Use an Opening."
    )


def test_low_ceilings_are_measured_at_the_bottom():
    room = replace(LOW, ceiling=PLAYER_HEIGHT)
    assert not problems(Lift("low", "high"), low=room)
    room = replace(LOW, ceiling=PLAYER_HEIGHT - 1)
    assert "too low for a player" in problems(Lift("low", "high"), low=room)[0]


def test_scripts_can_move_a_lift_with_a_tag():
    lift = Lift("low", "high", action=None, tag=7)
    assert problems(lift) == [
        "Area high: cannot be reached by a player.",
        "Lift low-high: nothing moves it. Add a Switch with an action for the tag 7.",
    ]
    call = Action("Plat_DownWaitUpStayLip", tag=7)
    trigger = Trigger(repeats=True)
    assert not problems(lift, Switch("low", (64, 100), action=call, trigger=trigger))


def test_fast_lifts():
    boarding = Trigger(Activation.WALK, repeats=True)
    lift = Lift("low", "high", name="lift", action=FAST, boarding=boarding)
    built = make(lift).build()

    assert {line.special for line in built.lines("low", "lift")} == {123}
    assert {line.special for line in built.lines("high", "lift")} == {120}
    assert not problems(Lift("low", "high", action=FAST), format=UDMF)


def test_lifts_go_down_to_their_lowest_neighbour():
    parts = PIT, Lift("low", "high", name="lift"), Opening("lift", "pit")
    plan = make(*parts, start=replace(START, x=300)).plan()

    assert "high" in plan.reachable("pit")


def test_every_side_shows_the_whole_picture():
    built = make(Lift("low", "high", name="lift")).build()

    lines = built.lines("low", "lift")
    offsets = [built.data.sidedefs[line.front_sidedef].x_offset for line in lines]
    assert len(lines) == 3 and not any(offsets)


def test_textures_of_the_room_move_with_the_lift():
    hidden = Style(wall_texture=LOW.style.wall_texture)
    built = make(Lift("low", "high", name="lift", style=hidden)).build()

    flags = {line.flags for line in built.lines("low", "lift")}
    assert not any(flag & LinedefFlags.LOWER_UNPEGGED for flag in flags)


def test_round_trip_is_lossless():
    saved = make(Lift("low", "high", trigger=Trigger(Activation.PUSH, repeats=True)))
    assert Map.from_json(saved.to_json()) == saved


def test_lifts_only_move_themselves_in_boom():
    built = make(Lift("low", "high", name="lift"), engine="boom").build()
    tag = built.sector("lift").tag

    assert tag and [sector.tag for sector in built.data.sectors].count(tag) == 1
    assert {line.tag for line in built.lines("low", "lift")} == {tag}
