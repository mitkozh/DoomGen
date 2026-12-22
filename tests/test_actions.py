"""Actions and triggers: the engine's names in every map format."""

from __future__ import annotations

import re

import pytest

from doomgen.engine import ACTIONS, LINE_TYPES
from doomgen.engine.actions import BY_HAND, Action, Activation, IdKind, Trigger
from doomgen.storage import InvalidValue
from doomgen.tools.acc import Acc
from doomgen.wad.formats import BOOM, DOOM, HEXEN
from doomgen.wad.mapdata import Linedef
from tests.helpers import acc_runs

TRIGGERS = {
    trigger.flags: trigger
    for activation in Activation
    for repeats in (False, True)
    for for_monsters in (False, True)
    for trigger in [Trigger(activation, repeats, for_monsters)]
}
TAG = 7


def new_line() -> Linedef:
    return Linedef(0, 1, 0, -1, flags=0, special=0, tag=0, args=())


def arguments_of(number: int, tag: int) -> tuple[int, ...]:
    """What a line type of Doom hands to its action."""
    values = [
        tag if argument == "tag" else int(argument)
        for argument in LINE_TYPES[number].arguments
    ]
    return tuple(values + [0] * (5 - len(values)))


class TestAction:
    def test_arguments_go_by_the_names_of_the_engine(self):
        action = Action("Door_Raise", tag=7, speed=64, delay=35)

        assert (action.number, action.arguments) == (12, (7, 64, 35, 0))
        assert str(action) == "Door_Raise(tag=7, speed=64, delay=35, lighttag=0)"

    def test_missing_arguments_are_those_of_doom(self):
        assert Action("Door_Raise").arguments == (0, 16, 150, 0)
        assert Action("Plat_DownWaitUpStayLip", tag=3).arguments == (3, 32, 105, 0, 0)
        assert Action("Thing_Remove").arguments == (0,)

    def test_mistakes_are_explained(self):
        with pytest.raises(ValueError, match="Did you mean 'Door_Raise'"):
            Action("Door_Rise")
        with pytest.raises(TypeError, match="no argument sped; it takes tag, speed"):
            Action("Door_Raise", sped=3)

    @pytest.mark.parametrize("tag", [None, 3.9, [1]])
    def test_arguments_are_numbers_or_names(self, tag):
        with pytest.raises(InvalidValue, match="tag: expected a whole number or text"):
            Action("Door_Raise", tag=tag)

    def test_all_ids_can_be_names(self):
        action = Action("Thing_Hate", hater="guard", hatee="thief")

        assert action.ids == [(IdKind.THING, "guard"), (IdKind.THING, "thief")]

    def test_only_actions_for_areas_take_a_tag(self):
        assert Action("Door_Raise").with_tag("gate").tag == "gate"
        assert Action("Teleport_NoFog", tid=1).with_tag(7).tag == 7
        with pytest.raises(ValueError, match="Exit_Normal does not affect areas"):
            Action("Exit_Normal").with_tag(7)

    def test_every_parameter_can_be_a_keyword(self):
        for name, kind in ACTIONS.items():
            assert all(parameter.isidentifier() for parameter in kind.parameters), name
            assert len(set(kind.parameters)) == len(kind.parameters) <= 5, name

    @pytest.mark.skipif(not acc_runs(), reason="no runnable acc compiler found")
    def test_numbers_match_the_script_compiler(self):
        source = (Acc().find().parent / "zspecial.acs").read_text()
        numbers = {
            name.lower(): int(number)
            for number, name in re.findall(r"\b(\d+):(\w+)\(", source)
        }
        shared = {name for name in ACTIONS if name.lower() in numbers}

        assert len(shared) > 150
        assert {name: ACTIONS[name].number for name in shared} == {
            name: numbers[name.lower()] for name in shared
        }


class TestFormats:
    @pytest.mark.parametrize("number", LINE_TYPES)
    def test_doom_format_knows_every_line_type(self, number):
        line_type = LINE_TYPES[number]
        parameters = ACTIONS[line_type.action].parameters
        action = Action(
            line_type.action,
            **dict(zip(parameters, arguments_of(number, TAG), strict=False)),
        )
        line = new_line()

        DOOM.set_action(line, action, TRIGGERS[line_type.flags])

        found = LINE_TYPES[line.special]
        assert (found.action, found.flags) == (line_type.action, line_type.flags)
        assert arguments_of(line.special, line.tag) == arguments_of(number, TAG)
        assert line.flags == 0

    def test_doom_format_rejects_what_it_cannot_do(self):
        with pytest.raises(ValueError, match=r"no line type for Door_Raise\(tag=1"):
            DOOM.set_action(new_line(), Action("Door_Raise", tag=1, speed=5), BY_HAND)

    @pytest.mark.parametrize(
        "action, trigger, number, tag",
        [
            (
                Action("Door_Open", tag=5, speed=128),
                Trigger(Activation.SHOOT),
                0x3C00 | 1 << 5 | 3 << 3 | 4,
                5,
            ),
            (
                Action("Door_Raise", speed=64, delay=300, lighttag=4),
                BY_HAND,
                0x3C00 | 2 << 8 | 1 << 7 | 2 << 3 | 7,
                4,
            ),
            (
                Action("Door_LockedRaise", tag=3, speed=32, lock=1),
                Trigger(Activation.WALK),
                0x3800 | 1 << 6 | 1 << 3 | 0,
                3,
            ),
            (
                Action("Plat_DownWaitUpStayLip", tag=2, speed=128),
                Trigger(repeats=True),
                0x3400 | 1 << 6 | 3 << 3 | 3,
                2,
            ),
            (
                Action("Floor_RaiseByValueTimes8", tag=2, speed=64, height=4),
                Trigger(Activation.WALK, for_monsters=True),
                0x6000 | 7 << 7 | 1 << 6 | 1 << 5 | 3 << 3 | 0,
                2,
            ),
            (
                Action("Generic_Stairs", tag=2, speed=16, step=24, dir_igntxt=1),
                Trigger(),
                0x3000 | 1 << 8 | 3 << 6 | 2 << 3 | 2,
                2,
            ),
        ],
        ids=lambda value: value.name if isinstance(value, Action) else "",
    )
    def test_boom_combines_actions_from_bits(self, action, trigger, number, tag):
        line = new_line()

        BOOM.set_action(line, action, trigger)

        assert (line.special, line.tag) == (number, tag)
        with pytest.raises(ValueError, match="Doom format has no line type"):
            DOOM.set_action(new_line(), action, trigger)

    def test_boom_prefers_the_line_types_of_doom(self):
        line = new_line()
        BOOM.set_action(line, Action("Door_Raise"), BY_HAND)

        assert line.special == 1

    @pytest.mark.parametrize(
        "action",
        [
            Action("Door_Open", tag=5, speed=20),
            Action("Floor_RaiseByValue", tag=5, speed=8, height=25),
            Action("Plat_DownWaitUpStay", tag=5, speed=128),
            Action("Floor_RaiseByValue", tag=5, speed=64, height=24, crush=10),
        ],
    )
    def test_boom_rejects_what_its_bits_cannot_say(self, action):
        with pytest.raises(ValueError, match="Boom format has no line type"):
            BOOM.set_action(new_line(), action, Trigger())

    def test_boom_has_a_flag_for_using_what_is_behind(self):
        line = new_line()
        line.flags = 4
        BOOM.set_action(line, Action("Exit_Normal"), Trigger(Activation.USE_THROUGH))

        assert (line.special, line.flags) == (11, 4 | 0x200)

    def test_hexen_format_takes_every_combination(self):
        line = new_line()
        trigger = Trigger(Activation.SHOOT, repeats=True)

        HEXEN.set_action(line, Action("Door_Raise", tag=1, speed=5), trigger)

        assert (line.special, line.args) == (12, (1, 5, 150, 0))
        assert line.flags == 0x200 | 3 << 10

    def test_hexen_format_has_another_meaning_for_any_walk(self):
        action, trigger = Action("Door_Open", tag=1), Trigger(Activation.ANY_WALK)

        with pytest.raises(ValueError, match="Hexen format has no trigger AnyCross"):
            HEXEN.set_action(new_line(), action, trigger)

    def test_a_new_trigger_replaces_the_old_one(self):
        line = new_line()
        line.flags = 1

        HEXEN.set_action(line, Action("Door_Raise"), BY_HAND)
        HEXEN.set_action(line, Action("Exit_Normal"), Trigger(Activation.WALK))

        assert (line.special, line.flags) == (243, 1)

    @pytest.mark.parametrize(
        "name, trigger, number",
        [
            ("Door_Raise", BY_HAND, 1),
            ("Plat_DownWaitUpStayLip", Trigger(repeats=True), 62),
            ("Exit_Normal", Trigger(), 11),
            ("Exit_Normal", Trigger(Activation.WALK), 52),
            ("Teleport", Trigger(Activation.WALK, True, True), 97),
        ],
    )
    def test_well_known_line_types(self, name, trigger, number):
        line = new_line()
        DOOM.set_action(line, Action(name), trigger)

        assert line.special == number
