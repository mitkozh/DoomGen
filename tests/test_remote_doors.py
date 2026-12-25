"""Doors that a switch somewhere else opens."""

from __future__ import annotations

import pytest

from doomgen import (
    UDMF,
    Action,
    Door,
    Exit,
    Key,
    Lock,
    Script,
    ScriptType,
    Switch,
    Thing,
)
from tests.helpers import acc_runs

from .test_locks import make, problems

OPEN = Action("Door_Open", tag=7)
FAR = "Door a-b: what moves it cannot be reached. "


def door(start: str, end: str, tag: int) -> Door:
    return Door(start, end, action=None, tag=tag)


def switch(area: str, tag: int) -> Switch:
    return Switch(area, action=Action("Door_Open", tag=tag))


def test_the_door_has_no_action_of_its_own():
    built = make(door("a", "b", 7), Switch("a", (64, 64), action=OPEN)).build()

    assert {line.special for line in built.lines("a", "a-b")} == {0}
    [line, *_] = built.lines("a", "a-switch")
    assert (line.special, line.tag) == (103, 7)


@pytest.mark.parametrize(
    "parts, areas",
    [
        ([door("a", "b", 1)], "a"),
        ([door("a", "b", 1), switch("a", 1)], "ab"),
        ([door("a", "b", 1), switch("b", 1)], "a"),
        ([door("a", "b", 1), switch("a", 2)], "a"),
        ([door("a", "b", 1), door("b", "c", 2), switch("a", 1), switch("b", 2)], "abc"),
        ([door("a", "b", 1), door("b", "c", 2), switch("a", 2), switch("c", 1)], "a"),
        (
            [
                door("a", "b", 1),
                Door("b", "c", lock="RED"),
                switch("a", 1),
                Thing("RED_KEYCARD", 256, 0),
            ],
            "abc",
        ),
    ],
)
def test_players_open_doors_with_the_switches_they_reach(parts, areas):
    found = make(*parts).plan().reachable("PLAYER1_START")
    assert found & {*"abcd"} == {*areas}


@pytest.mark.parametrize("has_key", [True, False])
def test_switches_can_take_a_key(has_key):
    action = Action("Door_LockedRaise", tag=1, speed=64, delay=0, lock=Lock.RED)
    parts = [door("a", "b", 1), Switch("a", (64, 64), action=action)]
    if has_key:
        parts.append(Thing("RED_KEYCARD", 32, 0))
    found = problems(*parts, format=UDMF)
    locked = "Door a-b: the key cannot be reached. "
    assert any(problem.startswith(locked) for problem in found) != has_key


def test_things_can_open_doors():
    item = Thing("CLIP", 64, 0, action=OPEN)
    found = problems(door("a", "b", 7), item, format=UDMF)
    assert not any(problem.startswith("Door") for problem in found)


def test_keys_are_hidden_where_switches_lead():
    parts = door("a", "b", 1), switch("a", 1), Door("b", "c", lock="RED")
    built = make(*parts, Key("RED_KEYCARD")).build()
    assert 128 <= built.data.things[-1].x < 384


def test_doors_that_nothing_opens_are_reported():
    message = "nothing moves it. Add a Switch with an action for the tag 7."
    assert f"Door a-b: {message}" in problems(door("a", "b", 7))


def test_only_the_first_stuck_door_is_reported():
    other = Switch("b", action=Action("Door_Open", tag=2), name="other")
    parts = door("a", "b", 1), door("b", "c", 2), switch("b", 1), other
    found = [problem for problem in problems(*parts) if "moves it" in problem]
    assert found == [FAR + "Players have to get there before it moves."]


@pytest.mark.parametrize(
    "part",
    [switch("a", 5), Exit("a", (64, 64), action=Action("Floor_LowerToLowest", tag=5))],
)
def test_tags_without_an_area_are_reported(part):
    found = problems(part, format=UDMF)
    name = f"{type(part).__name__} {part.default_name}"
    assert f"{name}: no area has the tag 5 of its action." in found


@pytest.mark.skipif(not acc_runs(), reason="ACC is not available")
def test_scripts_can_open_doors():
    script = Script(ScriptType.OPEN, "Door_Open(7, 16);")
    found = problems(door("a", "b", 7), script)
    assert not any("moves it" in problem for problem in found)
