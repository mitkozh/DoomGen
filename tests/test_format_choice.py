"""Maps get the simplest format that can store them."""

from __future__ import annotations

from dataclasses import replace

import pytest
from shapely.geometry import box

from doomgen import (
    DOOM,
    HEXEN,
    UDMF,
    Action,
    Activation,
    Corridor,
    Damage,
    Door,
    Engine,
    Opening,
    Script,
    Style,
    Switch,
    Thing,
    Trigger,
)
from doomgen.engine.specials import LinedefFlags
from doomgen.storage import InvalidValue
from doomgen.tools.acc import Acc
from tests.test_map import DEPOT, HALL, START, make

PUSH = Trigger(Activation.PUSH)
OPEN_DOOR = Action("Door_Open", tag=300)
SPOT = Thing("MAP_SPOT", 0, 0)


def hall(**settings):
    return replace(HALL, **settings)


@pytest.mark.parametrize(
    "parts, format",
    [
        ([HALL], DOOM),
        ([hall(damage=Damage(20))], DOOM),
        ([HALL, DEPOT, Door("hall", "depot", lock="RED")], DOOM),
        ([HALL, DEPOT, Door("hall", "depot", trigger=PUSH)], HEXEN),
        ([HALL, Script("OPEN", "Delay(1);")], HEXEN),
        ([HALL, replace(SPOT, tid="spot")], HEXEN),
        ([hall(tag=300), Switch("hall", action=OPEN_DOOR, trigger=PUSH)], UDMF),
        ([hall(damage=Damage(3))], UDMF),
        ([hall(damage=Damage(20, interval=10))], UDMF),
        ([hall(damage=Damage(5), special=9)], UDMF),
        ([hall(style=Style(light_color="#ff0000"))], UDMF),
        ([hall(extra={"gravity": 0.5})], UDMF),
        ([HALL, replace(SPOT, extra={"alpha": 0.5})], UDMF),
    ],
)
def test_the_simplest_format_is_chosen(parts, format, monkeypatch):
    monkeypatch.setattr(Acc, "compile", lambda *_, **__: b"ACS")

    assert make(START, *parts).build().data.format == format


@pytest.mark.parametrize(
    "part, format, message",
    [
        (Script("OPEN", "Delay(1);"), DOOM, "Doom format has no scripts"),
        (Switch("hall", action=OPEN_DOOR, trigger=PUSH), DOOM, "Doom format has no"),
        (Switch("hall", action=OPEN_DOOR, trigger=PUSH), HEXEN, "no arguments above"),
        (replace(SPOT, tid=7), DOOM, "Doom format has no ids"),
        (replace(SPOT, extra={"alpha": 0.5}), HEXEN, "only UDMF has alpha"),
    ],
)
def test_what_a_chosen_format_cannot_store_is_an_error(
    part, format, message, monkeypatch
):
    monkeypatch.setattr(Acc, "compile", lambda *_, **__: b"ACS")
    problems = make(hall(tag=300), START, part, format=format).problems()
    [error] = [problem for problem in problems if problem.is_error]

    assert message in error.message


def test_extra_fields_end_up_where_they_belong():
    fields = {"gravity": 0.5, "light": 32, "blocksight": True}
    lamp = Thing("TECH_LAMP", 0, 0, extra={"alpha": 0.5})
    data = make(hall(extra=fields), START, lamp).build().data

    assert data.sectors[0].extra == {"gravity": 0.5}
    assert all(side.extra == {"light": 32} for side in data.sidedefs)
    assert all(line.extra == {"blocksight": True} for line in data.linedefs)
    text = UDMF.write(data)["TEXTMAP"].decode()
    for line in ("gravity = 0.5;", "light = 32;", "blocksight = true;"):
        assert line in text


@pytest.mark.parametrize(
    "fields, message",
    [
        ({"gravty": 1}, "extra.gravty: unknown setting. Did you mean 'gravity'?"),
        ({"gravity": "low"}, "extra.gravity: expected a number"),
        ({"heightfloor": 8}, "extra.heightfloor: unknown setting"),
    ],
)
def test_unknown_extra_fields_are_rejected(fields, message):
    with pytest.raises(InvalidValue) as caught:
        hall(extra=fields)

    assert str(caught.value).startswith(message)


def test_openings_can_have_fields_of_lines():
    fields = {"blockprojectiles": True, "alpha": 0.5, "light": 32}
    opening = Opening("hall", "depot", extra=fields)
    built = make(HALL, DEPOT, START, opening).build()
    [line] = built.lines("hall", "depot")
    others = [other for other in built.data.linedefs if other is not line]

    assert built.data.format is UDMF
    assert line.extra == {"blockprojectiles": True, "alpha": 0.5}
    assert built.data.sidedefs[line.front_sidedef].extra == {"light": 32}
    assert not any(other.extra for other in others)
    assert not make(HALL, DEPOT, START, opening).problems()


@pytest.mark.parametrize("field", ["blocking", "blockplayers", "jumpover"])
@pytest.mark.parametrize("passage", [Opening, Door, Corridor])
def test_the_plan_knows_which_lines_stop_players(passage, field):
    rooms = HALL, replace(DEPOT, outline=box(300, -350, 900, 350)), START
    if passage is not Corridor:
        rooms = HALL, DEPOT, START
    found = make(*rooms, passage("hall", "depot", extra={field: True}))
    messages = [problem.message for problem in found.problems()]

    assert found.plan().reachable("PLAYER1_START") == {"hall"}
    assert "cannot be reached by a player" in messages


@pytest.mark.parametrize(
    "flag, format",
    [("NOT_ON_MAP", DOOM), ("BLOCK_PLAYERS", HEXEN), ("RAILING", UDMF)],
)
def test_flags_of_lines_choose_the_format(flag, format):
    flag = LinedefFlags[flag]
    depot = replace(DEPOT, must_reach=False)
    built = make(HALL, depot, Opening("hall", "depot", flags=flag), START).build()

    assert built.data.format is format
    assert all(line.flags & flag for line in built.lines("hall", "depot"))
    is_open = "depot" in built.plan.reachable("PLAYER1_START")
    assert is_open == (flag is LinedefFlags.NOT_ON_MAP)


@pytest.mark.parametrize(
    "flag, settings",
    [
        ("BLOCK_PLAYERS", {"format": DOOM}),
        ("RAILING", {"format": HEXEN}),
        ("RAILING", {"engine": Engine.BOOM}),
    ],
)
def test_formats_without_a_flag_are_an_error(flag, settings):
    opening = Opening("hall", "depot", flags=LinedefFlags[flag])
    found = make(HALL, DEPOT, opening, START, **settings).problems()

    assert any(f"format has no line flag {flag}" in one.message for one in found)


def test_openings_can_start_actions():
    opening = Opening("hall", "depot", action=Action("Exit_Normal"), line_id="way")
    built = make(HALL, DEPOT, opening, START).build()

    assert built.data.format is UDMF
    assert {line.special for line in built.lines("hall", "depot")} == {243}


def test_only_text_maps_have_fields_of_lines():
    opening = Opening("hall", "depot", extra={"blocksight": True})
    [problem] = make(HALL, DEPOT, START, opening, format=HEXEN).problems()

    assert problem.message == "only UDMF has blocksight"
