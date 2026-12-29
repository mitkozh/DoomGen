"""Locked doors and their keys."""

from __future__ import annotations

from dataclasses import replace

import pytest
from shapely.geometry import box

from doomgen import (
    HEXEN,
    UDMF,
    Action,
    Area,
    Door,
    Key,
    Lock,
    Map,
    Opening,
    Openings,
    Part,
    Reaches,
    Style,
    Switch,
    Thing,
    ThingFlags,
    Trigger,
)
from doomgen.engine import LINE_TYPES, TEXTURES
from doomgen.engine.actions import BY_HAND
from doomgen.engine.locks import lock_number, opens
from doomgen.engine.things import ALL_SKILLS
from doomgen.wad.formats import DOOM
from doomgen.wad.mapdata import Linedef

START = Thing("PLAYER1_START", 0, 0)
ROOMS = [
    Area(name, box(x - 128, -128, x + 128, 128))
    for name, x in zip("abcd", range(0, 1024, 256), strict=True)
]


def make(*parts: Part, **settings) -> Map:
    """Four rooms in a row, with the player in the first one."""
    bounds = (-128, -128, 896, 128)
    return Map((*ROOMS, START, *parts), bounds=bounds, **settings)


def problems(*parts: Part, **settings) -> list[str]:
    return [str(problem) for problem in make(*parts, **settings).problems()]


def doors(*locks: str | None) -> list[Door]:
    return [
        Door(start, end, lock=lock)
        for start, end, lock in zip("abc", "bcd", locks, strict=True)
    ]


class TestLocks:
    def test_numbers_are_those_of_the_engine(self):
        assert (Lock.RED_KEYCARD, Lock.RED, Lock.ALL_COLORS) == (1, 129, 229)

    @pytest.mark.parametrize("lock", ["BLUE", Lock.BLUE, 130])
    def test_locks_have_a_name_and_a_number(self, lock):
        assert lock_number(lock) == 130

    @pytest.mark.parametrize("lock", ["BLEU", 77])
    def test_unknown_locks_are_rejected(self, lock):
        with pytest.raises(ValueError, match="unknown lock"):
            lock_number(lock)

    def test_a_lock_takes_one_key_of_every_group(self):
        assert opens({"RedSkull"}, Lock.RED)
        assert not opens({"RedSkull"}, Lock.RED_KEYCARD)
        assert not opens({"RedSkull", "BlueCard"}, Lock.ALL_COLORS)
        assert opens({"RedSkull", "BlueCard", "YellowCard"}, Lock.ALL_COLORS)


class TestActions:
    def test_doors_keep_their_settings(self):
        door = Action("Door_Raise", tag=7, speed=64).with_lock(Lock.RED)

        assert door == Action("Door_LockedRaise", tag=7, speed=64, lock=129)
        assert door.lock == 129

    def test_doors_that_stay_open_do_so_with_a_lock(self):
        assert Action("Door_Open").with_lock(1).options()["delay"] == 0

    @pytest.mark.parametrize("lock", [Lock.RED, Lock.BLUE, Lock.YELLOW])
    @pytest.mark.parametrize(
        "name, trigger", [("Door_Raise", BY_HAND), ("Door_Open", Trigger())]
    )
    def test_doom_format_has_a_line_type_for_every_color(self, name, trigger, lock):
        line = Linedef(0, 0, 0, -1, 0, 0, 0, ())

        DOOM.set_action(line, Action(name).with_lock(lock), trigger)

        assert LINE_TYPES[line.special].arguments[3] == str(lock.value)


class TestDoors:
    def test_the_door_shows_its_lock(self):
        built = make(*doors("RED", None, "YELLOW"), format=UDMF).build()

        fronts = [
            built.data.sidedefs[line.front_sidedef] for line in built.lines("a", "a-b")
        ]
        assert {side.upper_texture for side in fronts} == {"DOORRED"}
        assert {line.special for line in built.lines("a", "a-b")} == {13}
        assert {line.special for line in built.lines("b", "b-c")} == {12}

    def test_every_lock_texture_exists(self):
        for lock in Lock:
            door = make(Door("a", "b", lock=lock), format=UDMF)
            assert not any("unknown texture" in str(p) for p in door.problems())
        assert "DOORRED" in TEXTURES

    def test_a_chosen_style_stays(self):
        style = Style(wall_texture="BIGDOOR1")
        built = make(Door("a", "b", lock="RED", style=style), format=UDMF).build()

        [line, *_] = built.lines("a", "a-b")
        side = built.data.sidedefs[line.front_sidedef]
        assert side.upper_texture == style.wall_texture

    @pytest.mark.parametrize(
        "door, message",
        [
            (Door("a", "b", lock="RAD"), "unknown lock 'RAD'. Did you mean 'RED'?"),
            (Door("a", "b", lock="RED", action=None, tag=1), "a lock needs an action"),
            (Door("a", "b", lock="RED", action=Action("Exit_Normal")), "Exit_Normal"),
        ],
    )
    def test_impossible_locks(self, door, message):
        first, *_ = problems(door)
        assert first.startswith(f"Door a-b: {message}")


class TestSolvability:
    @pytest.mark.parametrize(
        "flags", [ThingFlags.EASY, ThingFlags.HARD | ThingFlags.COOPERATIVE]
    )
    def test_the_key_has_to_spawn_on_every_skill(self, flags):
        key = Thing("RED_KEYCARD", 32, 0, flags=flags)
        level = make(*doors("RED", None, None), key, Reaches("PLAYER1_START", "b"))

        assert [problem.message for problem in level.errors()] == [
            "the player cannot get there"
        ]
        assert any("key cannot be reached" in str(p) for p in level.problems())
        assert "b" not in level.plan().reachable("a")
        description = level.plan().describe(details=False)
        assert not description["areas"]["b"]["is_reachable"]
        assert all("b" not in step["areas"] for step in description["progress"])

    def test_different_keys_can_open_the_door_on_different_skills(self):
        easy = Thing("RED_KEYCARD", 32, 0, flags=ThingFlags.EASY)
        other = Thing("RED_SKULL_KEY", 64, 0, flags=ThingFlags.MEDIUM | ThingFlags.HARD)
        level = make(*doors("RED", None, None), easy, other)

        assert not level.problems()
        assert "d" in level.plan().reachable("PLAYER1_START")

    def test_a_forbidden_path_must_be_closed_on_every_skill(self):
        key = Thing("RED_KEYCARD", 32, 0, flags=ThingFlags.EASY)
        goal = Reaches("PLAYER1_START", "b", possible=False)

        assert make(*doors("RED", None, None), key, goal).errors()

    def test_keys_for_another_game_mode_do_not_open_a_door(self):
        key = Thing("RED_KEYCARD", 32, 0, flags=ALL_SKILLS | ThingFlags.COOPERATIVE)
        parts = *doors("RED", None, None), key

        assert "b" not in make(*parts).plan().reachable("PLAYER1_START")
        coop = make(*parts, Thing("PLAYER2_START", -64, 0))
        assert "b" in coop.plan().reachable("PLAYER2_START")
        assert "b" not in coop.plan().reachable("PLAYER1_START")

    def test_cooperative_maps_have_to_be_solvable_alone(self):
        key = Thing("RED_KEYCARD", 32, 0, flags=ALL_SKILLS | ThingFlags.COOPERATIVE)
        parts = *doors("RED", None, None), key, Reaches("PLAYER1_START", "d")
        alone = make(*parts)
        coop = make(*parts, Thing("PLAYER2_START", -64, 0))

        assert any("key cannot be reached" in str(p) for p in alone.problems())
        assert [str(p) for p in coop.problems()] == [str(p) for p in alone.problems()]
        assert make(*parts[:-2], Thing("RED_KEYCARD", 32, 0)).problems() == ()

    def test_a_missing_key_is_reported_once(self):
        assert problems(*doors("RED", "BLUE", None)) == [
            "Door a-b: the key cannot be reached. "
            "Players need RED_KEYCARD or RED_SKULL_KEY before they get here."
        ]

    def test_a_key_behind_its_own_door_is_reported(self):
        parts = [*doors("RED", None, None), Thing("RED_KEYCARD", 512, 0)]
        assert problems(*parts)[0].startswith("Door a-b: the key cannot be reached")

    def test_keys_can_open_the_way_to_others(self):
        keys = (Thing("RED_SKULL_KEY", 32, 0), Thing("BLUE_KEYCARD", 256, 0))
        assert problems(*doors("RED", "BLUE", None), *keys) == []

    def test_only_missing_colors_are_named(self):
        red = Thing("RED_KEYCARD", 32, 0)
        [problem] = problems(*doors("ALL_COLORS", None, None), red, format=UDMF)
        assert "Players need BLUE_KEYCARD or BLUE_SKULL_KEY and YELLOW" in problem

    def test_doors_with_a_tag_may_open_without_keys(self):
        switch = Switch("a", (64, 64), action=Action("Door_Open", tag=5))
        door = Door("a", "b", lock="RED", tag=5)
        found = problems(door, switch, format=UDMF)
        assert not any("key" in problem for problem in found)


class TestHiddenKeys:
    @pytest.mark.parametrize("seed", range(8))
    def test_all_doors_can_be_opened(self, seed):
        keys = Key("RED_KEYCARD"), Key("BLUE_SKULL_KEY"), Key("YELLOW_KEYCARD")
        hidden = make(*doors("RED", "BLUE", "YELLOW"), *keys, seed=seed)

        assert hidden.problems() == ()
        assert hidden.plan().reachable("PLAYER1_START") >= {*"abcd"}

    def test_they_are_not_next_to_the_player_if_possible(self):
        for seed in range(8):
            hidden = make(*doors(None, "RED", None), Key("RED_KEYCARD"), seed=seed)
            assert 128 <= hidden.build().data.things[-1].x < 384

    def test_areas_can_be_chosen(self):
        hidden = make(*doors(None, None, "RED"), Key("RED_KEYCARD", areas="a"))
        assert hidden.build().data.things[-1].x < 128

    def test_the_seed_decides(self):
        hidden = make(*doors(None, None, "RED"), Key("RED"))
        spots = {
            (thing.x, thing.y)
            for seed in range(5)
            for thing in replace(hidden, seed=seed).build().data.things[-1:]
        }
        assert len(spots) == 5

    @pytest.mark.parametrize(
        "key, message",
        [
            (Key("MEDIKIT"), "Key MEDIKIT: is not a key"),
            (Key("RED_KEYCRAD"), "Key RED_KEYCRAD: unknown kind of thing"),
            (Key("RED_KEYCARD", ("e",)), "Key RED_KEYCARD: there is no area 'e'"),
            (Key("RED_KEYCARD", ("b",)), "Key RED_KEYCARD: there is no area to hide"),
        ],
    )
    def test_impossible_keys(self, key, message):
        assert problems(*doors("RED", None, None), key)[0].startswith(message)


def test_locks_and_keys_are_saved():
    saved = make(*doors("RED", 130, None), Key("RED_KEYCARD", ("a",)), format=HEXEN)
    assert Map.from_json(saved.to_json()) == saved


def test_locks_can_be_given_by_name_or_as_a_member():
    assert Key(Lock.RED) == Key("RED")
    assert Door("a", "b", lock=Lock.RED).lock == Lock.RED


@pytest.mark.parametrize("first", [Openings(), Opening("a", "b")])
def test_an_opening_is_no_way_around_a_door(first):
    parts = first, Door("a", "b", width=64, lock="RED")

    assert "b" not in make(*parts).plan().reachable("PLAYER1_START")


def test_doors_that_open_by_hand_need_no_tag_in_boom():
    door = Door("a", "b", lock="RED")

    built = make(door, Key("RED"), engine="boom").build()

    assert {line.tag for line in built.data.linedefs} == {0}
