"""The same map data means the same thing in every map format."""

from __future__ import annotations

import pytest
from omg import MapEditor
from omg.lump import Lump
from omg.mapedit import Linedef, ZLinedef
from omg.udmf import UMapEditor

from doomgen.engine import FLAGS
from doomgen.engine.actions import Action, Activation, Trigger
from doomgen.engine.specials import LinedefFlags, SectorSpecial
from doomgen.engine.things import ALL_MODES, ALL_SKILLS, ThingFlags
from doomgen.wad.formats import DOOM, HEXEN, UDMF, MapFormat
from doomgen.wad.formats.text import LINE_FLAG_KEYS
from doomgen.wad.mapdata import DoomMapData


@pytest.fixture
def data() -> DoomMapData:
    data = DoomMapData("MAP01")
    data.behavior = b"ACS\0"
    side = data.add_sidedef(data.add_sector(special=SectorSpecial.DAMAGE_10, tag=7))
    data.add_linedef(data.add_vertex(0, 0), data.add_vertex(64, 0), side)
    return data


@pytest.fixture
def unscripted(data) -> DoomMapData:
    data.behavior = None
    return data


def read_text(data: DoomMapData) -> UMapEditor:
    return UMapEditor(as_lumps(UDMF.write(data)))


def read_records(format: MapFormat, data: DoomMapData) -> MapEditor:
    return MapEditor(as_lumps(format.write(data)))


def as_lumps(found: dict[str, bytes]) -> dict[str, Lump]:
    return {"_HEADER_": Lump(b"")} | {
        name: Lump(content) for name, content in found.items()
    }


def test_maps_without_scripts_are_still_recognized_as_hexen_format(unscripted):
    assert HEXEN.write(unscripted)["BEHAVIOR"].startswith(b"ACS")


def test_lines_are_written_in_the_records_of_the_format(data):
    assert isinstance(read_records(HEXEN, data).linedefs[0], ZLinedef)
    assert isinstance(read_records(DOOM, data).linedefs[0], Linedef)


def test_sector_types_get_their_hexen_number(data):
    assert read_records(HEXEN, data).sectors[0].type == 69
    assert read_text(data).sectors[0].special == 69


def test_sector_types_of_zdoom_replace_those_of_doom(data):
    data.sectors[0].extra["special"] = 115

    assert read_records(HEXEN, data).sectors[0].type == 115
    assert read_text(data).sectors[0].special == 115


@pytest.mark.parametrize("format", [DOOM, HEXEN, UDMF])
@pytest.mark.parametrize("number", [-1, 2**16])
def test_sector_types_have_to_fit(data, format, number):
    data.sectors[0].special = number

    with pytest.raises(ValueError, match="special"):
        format.write(data)


def test_actions_are_written_with_arguments_in_hexen_format(data):
    line = data.linedefs[0]

    lift = Action("Plat_DownWaitUpStayLip", tag=7)
    HEXEN.set_action(line, lift, Trigger(repeats=True))

    record = read_records(HEXEN, data).linedefs[0]
    assert (record.action, record.arg0, record.arg1, record.arg2) == (206, 7, 32, 105)
    assert record.repeat and record.trigger == 1


def test_actions_are_written_as_line_types_in_doom_format(unscripted):
    door = Action("Door_Raise", tag=7)
    DOOM.set_action(unscripted.linedefs[0], door, Trigger(repeats=True))

    record = read_records(DOOM, unscripted).linedefs[0]
    assert (record.action, record.tag) == (63, 7)


def test_things_without_game_modes_are_in_all_of_them(data):
    data.add_thing(0, 0, 1, flags=ThingFlags.EASY | ThingFlags.FRIENDLY)

    flags = ThingFlags(read_records(HEXEN, data).things[0].flags)
    assert flags == ThingFlags.EASY | ThingFlags.FRIENDLY | ALL_MODES


def test_text_maps_store_scripts_between_their_marks(data):
    data.scripts = "script 1 OPEN {}"

    assert list(UDMF.write(data)) == ["TEXTMAP", "BEHAVIOR", "SCRIPTS", "ENDMAP"]


def test_lines_in_text_maps_can_have_an_action_and_a_tag(unscripted):
    line = unscripted.linedefs[0]
    line.flags |= LinedefFlags.SECRET
    line.tag = 1000
    trigger = Trigger(Activation.SHOOT, repeats=True)
    UDMF.set_action(line, Action("Door_Open", tag=300, speed=8), trigger)

    assert vars(read_text(unscripted).linedefs[0]) == {
        "v1": 0,
        "v2": 1,
        "sidefront": 0,
        "sideback": -1,
        "id": 1000,
        "special": 11,
        "arg0": 300,
        "arg1": 8,
        "arg2": 0,
        "arg3": 0,
        "arg4": 0,
        "blocking": True,
        "secret": True,
        "repeatspecial": True,
        "impact": True,
    }


def test_lines_without_an_action_have_no_trigger(unscripted):
    assert "playercross" not in vars(read_text(unscripted).linedefs[0])


MODES = ("single", "coop", "dm")


@pytest.mark.parametrize(
    "flags, keys",
    [
        (ThingFlags.EASY, {"skill1", "skill2", *MODES}),
        (ThingFlags.MEDIUM | ThingFlags.SINGLE, {"skill3", "single"}),
        (ThingFlags.FRIENDLY | ThingFlags.AMBUSH, {"friend", "ambush", *MODES}),
        (ThingFlags.HARD | ThingFlags.DORMANT, {"skill4", "skill5", "dormant", *MODES}),
    ],
)
def test_things_in_text_maps_have_a_key_for_every_flag(unscripted, flags, keys):
    unscripted.add_thing(0, 0, 1, flags=flags)

    thing = vars(read_text(unscripted).things[0])
    assert {key for key, value in thing.items() if value is True} == keys


def test_text_in_text_maps_is_escaped(unscripted):
    unscripted.sectors[0].floor_texture = 'A"\\B'

    text = UDMF.write(unscripted)["TEXTMAP"]
    assert rb'texturefloor = "A\"\\B";' in text


def test_text_maps_reject_what_the_engine_would_cut_off(unscripted):
    unscripted.sectors[0].ceiling_height = 40000
    with pytest.raises(ValueError, match="sector 0 ceiling_height: 40000"):
        UDMF.write(unscripted)
    unscripted.sectors[0].ceiling_height = 128
    unscripted.linedefs[0].flags = 1 << 30
    with pytest.raises(ValueError, match="linedef 0: UDMF has no key for the flags"):
        UDMF.write(unscripted)


@pytest.mark.parametrize("field, value", [("light_level", "5"), ("floor_texture", 5)])
def test_text_maps_reject_values_of_the_wrong_kind(unscripted, field, value):
    setattr(unscripted.sectors[0], field, value)

    with pytest.raises(TypeError, match=f"sector 0 {field}: expected"):
        UDMF.write(unscripted)


def test_vertices_are_shared_after_rounding():
    data = DoomMapData()

    corners = [(100, 200), (100.4, 200.49), (300, 400)]

    assert [data.add_vertex(*corner) for corner in corners] == [0, 0, 1]


@pytest.mark.parametrize("format", [DOOM, HEXEN])
@pytest.mark.parametrize(
    "kind, field, value, message",
    [
        ("linedefs", "front_sidedef", 65536, "linedef 0 front_sidedef"),
        ("linedefs", "back_sidedef", -2, "linedef 0 back_sidedef"),
        ("linedefs", "tag", 0x10000, "linedef 0 tag"),
        ("linedefs", "args", (1, 2, 3, 4, 5, 6), "linedef 0: 6 arguments given"),
        ("sectors", "floor_height", 40000, "sector 0 floor_height"),
        ("sidedefs", "x_offset", 70000, "sidedef 0 x_offset"),
        ("things", "x", 40000, "thing 0 x"),
        ("things", "angle", 70000, "thing 0 angle"),
    ],
)
def test_records_reject_numbers_that_do_not_fit(
    data, format, kind, field, value, message
):
    data.add_thing(0, 0, 1)
    setattr(getattr(data, kind)[0], field, value)

    with pytest.raises(ValueError, match=message):
        format.write(data)


@pytest.mark.parametrize("format", [DOOM, HEXEN])
def test_records_store_negative_angles(data, format):
    data.add_thing(0, 0, 1, angle=-90)

    assert read_records(format, data).things[0].angle == 270


def test_hexen_format_stores_the_tag_of_a_line_as_an_action(data):
    data.linedefs[0].tag = 300
    line = read_records(HEXEN, data).linedefs[0]
    assert (line.action, line.arg0, line.arg4) == (121, 300 % 256, 300 // 256)

    data.linedefs[0].special = 80
    with pytest.raises(ValueError, match="no field for tag 300"):
        HEXEN.write(data)


@pytest.mark.parametrize(
    "stored, flags",
    [
        (7, ALL_SKILLS | ALL_MODES),
        (7 | 8, ALL_SKILLS | ALL_MODES | ThingFlags.AMBUSH),
        (7 | 16, ALL_SKILLS | ThingFlags.COOPERATIVE | ThingFlags.DEATHMATCH),
        (7 | 32, ALL_SKILLS | ThingFlags.SINGLE | ThingFlags.COOPERATIVE),
        (7 | 64, ALL_SKILLS | ThingFlags.SINGLE | ThingFlags.DEATHMATCH),
        (7 | 128, ALL_SKILLS | ALL_MODES | ThingFlags.FRIENDLY),
    ],
)
def test_doom_format_has_its_own_flags_for_things(stored, flags):
    assert DOOM.thing_flags(flags) == stored
    assert DOOM.read_thing_flags(stored) == flags


def test_old_editors_set_all_unknown_flags_of_things():
    assert DOOM.read_thing_flags(0x1FF) == DOOM.read_thing_flags(7 | 8 | 16)


def test_flags_that_doom_format_lacks_are_errors():
    with pytest.raises(ValueError, match="no flag DORMANT of things"):
        DOOM.thing_flags(ALL_SKILLS | ThingFlags.DORMANT)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), "\N{SNOWMAN}"])
def test_text_maps_cannot_store_everything(unscripted, value):
    unscripted.sectors[0].extra["comment"] = value

    with pytest.raises(ValueError, match="sector 0 comment: "):
        UDMF.write(unscripted)


def test_lines_have_a_name_for_every_flag():
    triggers = FLAGS["ML_REPEAT_SPECIAL"] | FLAGS["ML_MONSTERSCANACTIVATE"]

    assert sum(LinedefFlags) == sum(LINE_FLAG_KEYS) - triggers


def test_texture_names_have_to_fit(unscripted):
    unscripted.sectors[0].floor_texture = "TOO_LONG_NAME"

    with pytest.raises(ValueError, match="sector 0 floor_texture"):
        DOOM.write(unscripted)
