"""Reading and writing WAD files."""

from __future__ import annotations

from dataclasses import replace

import pytest

from doomgen import DOOM, UDMF, Engine, Map, MapInfo, write_wad
from doomgen.map.built import RECIPES
from doomgen.wad.file import InvalidWad, WadFile, validate_wad
from tests.helpers import make_wad
from tests.test_map import HALL, START, make


def test_lumps_are_grouped_by_map(tmp_path):
    path = tmp_path / "maps.wad"
    path.write_bytes(
        make_wad(
            {"INTRO": b"i", "MAP01": b"", "THINGS": b"1", "NODES": b"n"},
            {"MAP02": b"", "THINGS": b"2", "OUTRO": b"o"},
        )
    )

    wad = WadFile.read(path)

    assert wad.maps == {
        "MAP01": {"THINGS": b"1", "NODES": b"n"},
        "MAP02": {"THINGS": b"2"},
    }
    assert [name for name, _ in wad.lumps][::6] == ["INTRO", "OUTRO"]


def test_saved_files_read_the_same(tmp_path):
    wad = WadFile((("MARKER", b""), ("TEXT", b"abc"), ("TEXT", b"d")))

    wad.save(tmp_path / "new" / "folder" / "file.wad")

    assert WadFile.read(tmp_path / "new" / "folder" / "file.wad") == wad


@pytest.mark.parametrize(
    "content, message",
    [
        (b"", "is not a WAD"),
        (b"GARBAGE-DATA-HERE!!!", "is not a WAD"),
        (make_wad({"LUMP": b"x"})[:-1], "has no complete directory"),
        (
            b"PWAD\x01\0\0\0\x0c\0\0\0\x0f\x27\0\0\x04\0\0\0LUMP\0\0\0\0",
            "has only a part of LUMP",
        ),
    ],
)
def test_damaged_files_are_invalid(tmp_path, content, message):
    path = tmp_path / "bad.wad"
    path.write_bytes(content)

    with pytest.raises(InvalidWad, match=message):
        WadFile.read(path)
    assert not validate_wad(path)[0]


def test_missing_file_is_an_issue():
    valid, [issue] = validate_wad("/nonexistent/map.wad")

    assert not valid and "No such file" in issue


def test_wad_needs_a_map(tmp_path):
    path = tmp_path / "empty.wad"
    path.write_bytes(make_wad({"LUMP": b"x"}))

    assert validate_wad(path) == (False, [f"{path} has no maps"])


def test_a_wad_can_have_maps_in_different_formats(tmp_path):
    room = make(HALL, START)
    path = tmp_path / "maps.wad"

    has_nodes = write_wad(
        path,
        [
            replace(room, format=DOOM).build(),
            replace(room, format=UDMF, name="MAP02").build(),
        ],
    )

    maps = WadFile.read(path).maps
    assert has_nodes
    assert "NODES" in maps["MAP01"]
    assert "ZNODES" in maps["MAP02"]


def test_the_same_map_gives_the_same_file(tmp_path):
    files = [tmp_path / "first.wad", tmp_path / "second.wad"]
    for path in files:
        make(HALL, START).build().save(path)

    assert files[0].read_bytes() == files[1].read_bytes()


def test_text_maps_go_on_until_their_end():
    lumps = {"MAP01": b"", "TEXTMAP": b"", "DIALOGUE": b"", "ENDMAP": b"", "NOTE": b""}

    assert [*WadFile(tuple(lumps.items())).maps["MAP01"]] == [
        "TEXTMAP",
        "DIALOGUE",
        "ENDMAP",
    ]


def test_long_names_are_errors(tmp_path):
    with pytest.raises(ValueError, match="TOOLONGNAME has more than 8 letters"):
        WadFile((("TOOLONGNAME", b""),)).save(tmp_path / "map.wad")


INFO = MapInfo('The "Pit"', "D_RUNNIN", "SKY2", "MAP02")


def test_maps_can_have_a_title_and_music(tmp_path):
    first, second = (
        make(HALL, START, name=name, info=INFO).build() for name in ("MAP01", "MAP02")
    )

    write_wad(tmp_path / "maps.wad", [first, second], nodes=False)

    code = dict(WadFile.read(tmp_path / "maps.wad").others)["MAPINFO"].decode()
    assert 'map MAP01 "The \\"Pit\\""' in code and "map MAP02" in code
    assert 'sky1 = "SKY2"' in code


def test_the_sky_and_the_engine_of_a_title_are_checked():
    [unknown] = make(HALL, START, info=MapInfo(sky="SKY9")).problems()
    [too_old] = make(HALL, START, info=INFO, engine=Engine.BOOM).problems()

    assert unknown.message == "unknown texture 'SKY9'"
    assert too_old.message == "boom has no title, music or sky for single maps"


class TestRecipes:
    def test_saved_maps_can_be_opened_again(self, tmp_path):
        room, other = make(HALL, START, info=INFO), make(HALL, START, name="MAP02")

        write_wad(tmp_path / "maps.wad", [room.build(), other.build()])

        assert Map.from_wad(tmp_path / "maps.wad") == room
        assert Map.from_wad(tmp_path / "maps.wad", "MAP02") == other

    def test_other_files_have_none(self, tmp_path):
        built = make(HALL, START).build()
        (tmp_path / "map.wad").write_bytes(built.to_bytes(nodes=False))
        write_wad(tmp_path / "data.wad", [built.data], nodes=False)

        with pytest.raises(InvalidWad, match="no recipe for MAP07, only MAP01"):
            Map.from_wad(tmp_path / "map.wad", "MAP07")
        with pytest.raises(InvalidWad, match="has no maps with a recipe"):
            Map.from_wad(tmp_path / "data.wad")

    @pytest.mark.parametrize("content", [b"{", b"\xff", b"[1]"])
    def test_damaged_recipes_are_reported(self, content, tmp_path):
        WadFile(((RECIPES, content),)).save(tmp_path / "map.wad")

        with pytest.raises(InvalidWad, match="recipe"):
            Map.from_wad(tmp_path / "map.wad")
