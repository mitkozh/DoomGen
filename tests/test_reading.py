"""Maps from WADs, whoever made them."""

from __future__ import annotations

from dataclasses import replace

import pytest

from doomgen import (
    DOOM,
    HEXEN,
    UDMF,
    Damage,
    Door,
    Key,
    Map,
    Script,
    ScriptType,
    Style,
    Switch,
    Thing,
    read_map,
    write_wad,
)
from doomgen.engine.actions import Action
from doomgen.engine.specials import SectorSpecial
from doomgen.engine.things import ThingFlags
from doomgen.wad import InvalidWad
from tests.helpers import acc_runs, make_wad
from tests.test_map import DEPOT, HALL, START, make

ROOMS = make(
    replace(HALL, special=SectorSpecial.DAMAGE_5, tag=7),
    DEPOT,
    Door("hall", "depot", 64, lock="RED"),
    Switch("hall", action=Action("Light_Fade", tag=7, value=20, tics=8)),
    START,
    Thing("IMP", -500, 0, angle=90),
)


@pytest.mark.parametrize("format", [DOOM, HEXEN, UDMF], ids=["doom", "hexen", "udmf"])
def test_reading_gives_what_was_written(format, tmp_path):
    parts = (
        ROOMS.parts
        if format is not DOOM
        else (HALL, DEPOT, Door("hall", "depot", lock="RED"), Key("RED"), START)
    )
    built = replace(ROOMS, parts=parts, format=format).build()
    built.save(tmp_path / "map.wad")
    found = read_map(tmp_path / "map.wad")

    assert found.format is format
    assert found.sectors == built.data.sectors
    assert format.write(found) == format.write(built.data)


@pytest.mark.parametrize("format", [HEXEN, UDMF], ids=["hexen", "udmf"])
def test_sector_types_that_only_zdoom_has_are_kept(format, tmp_path):
    built = make(HALL, START, format=format).build()
    built.data.sectors[0].extra["special"] = 115
    built.save(tmp_path / "map.wad")

    assert read_map(tmp_path / "map.wad").sectors == built.data.sectors


def test_only_text_maps_keep_their_own_fields(tmp_path):
    hall = replace(HALL, damage=Damage(3, 7), style=Style(fog="#102030"))
    built = make(hall, replace(START, extra={"gravity": 0.5})).build()
    built.save(tmp_path / "map.wad")
    found = read_map(tmp_path / "map.wad")

    assert found.sectors[0].extra["damageamount"] == 3
    assert found.things[0].extra == {"gravity": 0.5}


@pytest.mark.skipif(not acc_runs(), reason="ACC does not run here")
def test_scripts_are_kept(tmp_path):
    built = make(HALL, START, Script(ScriptType.OPEN, 'Log(s:"hi");')).build()
    built.save(tmp_path / "map.wad")
    found = read_map(tmp_path / "map.wad")

    assert found.scripts == built.data.scripts
    assert found.behavior == built.data.behavior


def test_dialogues_are_kept(tmp_path):
    built = make(HALL, START, format=UDMF).build()
    built.data.dialogue = b'namespace = "ZDoom";'
    built.save(tmp_path / "map.wad")

    assert read_map(tmp_path / "map.wad").dialogue == built.data.dialogue


def test_a_changed_map_can_be_saved_with_others(tmp_path):
    make(HALL, START).build().save(tmp_path / "old.wad")
    old = read_map(tmp_path / "old.wad")
    old.sectors[0].light_level = 80
    new = Map((HALL, START), name="MAP02").build()

    assert write_wad(tmp_path / "both.wad", [old, new])
    assert read_map(tmp_path / "both.wad", "MAP01").sectors[0].light_level == 80
    assert read_map(tmp_path / "both.wad", "MAP02").sectors[0].light_level == 160


TEXT = b"""
namespace = "zdoom"; // as other editors write it
linedef { v1 = 0; v2 = 1; sidefront = 0; special = 11; playeruse = true;
          monstercross = true; comment = "door \\"A\\""; }
thing { x = 8.000; y = -4.000; type = 1; skill1 = true; skill3 = true; }
"""


def test_text_maps_keep_decimals_and_slopes(tmp_path):
    text = b"""namespace = "zdoom";
    vertex { x = 12.5; y = -3.125; zfloor = 24.0; } vertex { x = 64.0; y = 0.0; }
    linedef { v1 = 0; v2 = 1; sidefront = 0; }
    thing { x = 0.5; y = 8.0; type = 1; height = 1.25; skill1 = true; }"""
    path = tmp_path / "other.wad"
    path.write_bytes(make_wad({"MAP01": b"", "TEXTMAP": text, "ENDMAP": b""}))
    found = read_map(path)
    path.write_bytes(make_wad({"MAP01": b"", **UDMF.write(found)}))

    assert (found.vertices[0].x, found.vertices[0].y) == (12.5, -3.125)
    assert found.vertices[0].extra == {"zfloor": 24.0}
    assert (found.things[0].x, found.things[0].height) == (0.5, 1.25)
    again = read_map(path)
    assert (again.vertices, again.things) == (found.vertices, found.things)


def test_nothing_in_a_text_map_gets_lost(tmp_path):
    path = tmp_path / "other.wad"
    path.write_bytes(make_wad({"E1M1": b"", "TEXTMAP": TEXT, "ENDMAP": b""}))
    found = read_map(path)
    [line], [thing] = found.linedefs, found.things

    assert found.name == "E1M1"
    assert line.extra == {"monstercross": True, "comment": 'door "A"'}
    assert (thing.x, thing.y) == (8, -4)
    text = UDMF.write(found)["TEXTMAP"].decode()
    for kept in ("playeruse = true", "monstercross = true", 'door \\"A\\"'):
        assert kept in text
    assert "skill1 = true" in text and "skill2" not in text
    assert "single = false" in text


@pytest.mark.parametrize(
    "lumps, message",
    [
        ({"LUMP": b""}, "has no maps"),
        ({"MAP05": b"", "THINGS": b""}, "has no map MAP01, only MAP05"),
        ({"MAP01": b"", "TEXTMAP": b"thing {"}, "not a valid text map"),
        ({"MAP01": b"", "TEXTMAP": b'namespace="Doom";'}, "is for Doom, not for ZDoom"),
        (
            {"MAP01": b"", "TEXTMAP": b'namespace="ZDoom"; sector {lightlevel=1.5;}'},
            "sector 0 has lightlevel 1.5, not a whole number",
        ),
        (
            {"MAP01": b"", "TEXTMAP": b'namespace="ZDoom"; vertex {x="a";y=0;}'},
            "vertex 0 has x a, not a whole number",
        ),
    ],
)
def test_other_files_are_errors(lumps, message, tmp_path):
    path = tmp_path / "bad.wad"
    path.write_bytes(make_wad(lumps))

    with pytest.raises(InvalidWad, match=message):
        read_map(path, "MAP01")


@pytest.mark.parametrize(
    "text, expected",
    [
        ("//\n x = 1;", 1),
        ("/* x = 2; */ x = 1;", 1),
        ("X = -0;", 0),
        ("x = 0x10;", 16),
        ("x = 010;", 8),
        ("x = 1e2;", 100),
        ("x = +1.5;", 1.5),
        ("x = -.5;", -0.5),
    ],
)
def test_text_maps_can_be_written_in_many_ways(text, expected, tmp_path):
    source = f'namespace = "ZDoom"; thing {{ {text} y = 0; type = 1; solo = TRUE; }}'
    path = tmp_path / "other.wad"
    lumps = {"MAP01": b"", "TEXTMAP": source.encode(), "ENDMAP": b""}
    path.write_bytes(make_wad(lumps))
    [thing] = read_map(path).things

    assert thing.x == expected
    assert thing.extra["solo"] is True


def test_text_with_accents_survives(tmp_path):
    data = make(HALL, START, format=UDMF).build().data
    data.sectors[0].extra["comment"] = "caf\u00e9"
    write_wad(tmp_path / "map.wad", [data])

    assert read_map(tmp_path / "map.wad").sectors[0].extra == {"comment": "caf\u00e9"}


def test_doom_format_keeps_the_flags_of_things(tmp_path):
    flags = ThingFlags.HARD | ThingFlags.COOPERATIVE | ThingFlags.AMBUSH
    built = make(HALL, START, Thing("IMP", 0, 0, flags=flags), format=DOOM).build()
    built.save(tmp_path / "map.wad")

    assert read_map(tmp_path / "map.wad").things[1] == built.data.things[1]


def test_changes_after_reading_reuse_the_corners(tmp_path):
    make(HALL, START).build().save(tmp_path / "map.wad")
    found = read_map(tmp_path / "map.wad")
    corner = found.vertices[2]

    assert found.add_vertex(corner.x, corner.y) == 2


def test_small_numbers_and_lines_of_text_survive(tmp_path):
    extra = {"gravity": 1e-5, "comment": 'two\n"lines"'}
    data = make(HALL, START, format=UDMF).build().data
    data.sectors[0].extra.update(extra)
    write_wad(tmp_path / "map.wad", [data])

    assert read_map(tmp_path / "map.wad").sectors[0].extra == extra
